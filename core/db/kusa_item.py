import pytz
import datetime
from .models import KusaBase, KusaItemList, KusaItemStorage
from tortoise.expressions import F
from . import user as user_db
from core.utils import romanNumToInt


async def getItem(itemName) -> KusaItemList:
    return await KusaItemList.filter(name=itemName).first()


async def createKusaItem(name, itemType, detail=None) -> KusaItemList:
    return await KusaItemList.create(name=name, type=itemType, detail=detail)


async def getItemsByType(itemType):
    return await KusaItemList.filter(type=itemType).all()


async def getItemAmount(userId, itemName) -> int:
    item = await getItem(itemName)
    if item:
        itemStorage = await KusaItemStorage.filter(user_id=userId, item=item).first()
        if itemStorage:
            return itemStorage.amount
    return 0


async def getItemStorageInfo(userId, itemName) -> KusaItemStorage:
    item = await getItem(itemName)
    if item:
        return await KusaItemStorage.filter(user_id=userId, item=item).first()
    else:
        raise ValueError("Item not found")


async def getItemStorageListByItem(itemName):
    item = await getItem(itemName)
    if not item:
        return []
    return await KusaItemStorage.filter(item=item, allowUse=True, amount__gt=0).all()


async def getUserIdListByItem(itemName):
    item = await getItem(itemName)
    if not item:
        return []
    storageList = await KusaItemStorage.filter(item=item, allowUse=True, amount__gt=0).all()
    return [storage.user_id for storage in storageList]


async def getTechLevel(userId, techNamePrefix) -> int:
    techList = await KusaItemStorage.filter(user_id=userId, item__name__contains=techNamePrefix).all()
    if not techList:
        return 0
    techItemList = [await tech.item.all() for tech in techList]
    techLevelList = [romanNumToInt(techItem.name[len(techNamePrefix):]) for techItem in techItemList]
    return max(techLevelList) if techLevelList else 0


async def changeItemAmount(userId, itemName, increaseAmount):
    if increaseAmount == 0:
        return True

    item = await getItem(itemName)
    if not item:
        return False

    if increaseAmount > 0:
        existing = await KusaItemStorage.filter(user_id=userId, item=item).first()
        if existing:
            await KusaItemStorage.filter(user_id=userId, item=item).update(amount=F('amount') + increaseAmount)
        else:
            unifiedUser = await user_db.getUnifiedUser(userId)
            await KusaItemStorage.create(user=unifiedUser, item=item, amount=increaseAmount)
    else:
        affected = await KusaItemStorage.filter(
            user_id=userId, item=item, amount__gte=-increaseAmount
        ).update(amount=F('amount') + increaseAmount)
        if affected == 0:
            raise ValueError("Item amount cannot be negative")
        await KusaItemStorage.filter(user_id=userId, item=item, amount__lte=0).delete()

    return True


async def deductItemAmount(userId, itemName, amount) -> bool:
    """原子扣减物品数量，数量不足返回 False

    必须在调用方事务内执行；扣到 0 时删除整行，与 changeItemAmount 的清理语义保持一致。
    """
    if amount <= 0:
        return False

    item = await getItem(itemName)
    if not item:
        return False

    affected = await KusaItemStorage.filter(
        user_id=userId, item=item, amount__gte=amount
    ).update(amount=F('amount') - amount)
    if affected == 0:
        return False

    await KusaItemStorage.filter(user_id=userId, item=item, amount__lte=0).delete()
    return True


async def changeItemAllowUse(userId, itemName, allowUse):
    item = await getItem(itemName)
    if not item:
        return False

    affected = await KusaItemStorage.filter(user_id=userId, item=item).update(allowUse=allowUse)
    return bool(affected)


async def updateTimeLimitedItem(userId, itemName, duration, amount=1):
    item = await getItem(itemName)
    if not item:
        return False
    if amount <= 0:
        await removeTimeLimitedItem(userId, itemName)
        return True

    now = datetime.datetime.now().timestamp()
    storage = await KusaItemStorage.filter(user_id=userId, item=item).first()
    if not storage:
        unifiedUser = await user_db.getUnifiedUser(userId)
        await KusaItemStorage.create(
            user=unifiedUser, item=item, amount=amount, timeLimitTs=now + duration)
    elif storage.timeLimitTs is None:
        # 既有行未设时限时 F('timeLimitTs')+duration 会算出 NULL（永不过期），
        # 改为按当前时间起算
        await KusaItemStorage.filter(user_id=userId, item=item).update(
            amount=amount, timeLimitTs=now + duration)
    else:
        await KusaItemStorage.filter(user_id=userId, item=item).update(
            amount=amount, timeLimitTs=F('timeLimitTs') + duration)

    return True


async def removeTimeLimitedItem(userId, itemName):
    item = await getItem(itemName)
    if not item:
        return False

    itemStorage = await KusaItemStorage.filter(user_id=userId, item=item).first()
    if itemStorage:
        await itemStorage.delete()
        return True
    return False


async def cleanTimeLimitedItems():
    now = datetime.datetime.now().timestamp()
    return await KusaItemStorage.filter(timeLimitTs__lt=now).delete()


async def deleteItemWithStorages(item: KusaItemList) -> int:
    """删除物品及其全部持有记录，返回删除前的持有者数量

    注意：本函数包含多条写语句且自身不开启事务，必须在调用方事务内执行。
    """
    owner_count = await KusaItemStorage.filter(item=item, amount__gt=0).count()
    await KusaItemStorage.filter(item=item).delete()
    await item.delete()
    return owner_count


async def getShopItemList(priceType):
    return await KusaItemList.filter(shopPrice__not_isnull=True, priceType=priceType).order_by('shopPrice').all()


async def getStoragesOrderByAmountDesc(itemName):
    item = await getItem(itemName)
    if item:
        return await KusaItemStorage.filter(item=item).order_by('-amount').all()
    return []


async def cleanAllG(userId):
    items = await getItemsByType('G')
    for item in items:
        gStorage = await KusaItemStorage.filter(user_id=userId, item=item).first()
        if gStorage:
            await gStorage.delete()


async def getActiveGResetUserIds():
    """G 周期重置的活跃候选：持有正数 G，或持有扭秤装置（允许使用状态不参与判定）。"""
    g_items = await getItemsByType('G')
    item_names = [item.name for item in g_items] + ['扭秤装置']
    rows = await KusaItemStorage.filter(item_id__in=item_names, amount__gt=0).values_list(
        'user_id', flat=True
    )
    candidate_ids = {user_id for user_id in rows if user_id is not None}
    if not candidate_ids:
        return []
    existing_ids = set(await KusaBase.filter(user_id__in=candidate_ids).values_list(
        'user_id', flat=True
    ))
    return sorted(candidate_ids & existing_ids)


async def batchGetItemStorage(userIdList, itemNames):
    """
    批量获取多个用户的多个物品存储信息
    返回: {userId: {itemName: KusaItemStorage或None}}
    """
    items = await KusaItemList.filter(name__in=itemNames).all()
    itemNameToItem = {item.name: item for item in items}
    
    storages = await KusaItemStorage.filter(user_id__in=userIdList, item_id__in=itemNames).prefetch_related('item').all()
    
    result = {userId: {name: None for name in itemNames} for userId in userIdList}
    for storage in storages:
        userId = storage.user_id
        itemName = storage.item.name
        if userId in result and itemName in result[userId]:
            result[userId][itemName] = storage
    
    return result


async def batchGetItemAmounts(userIdList, itemNames):
    """
    批量获取多个用户的多个物品数量
    返回: {userId: {itemName: amount}}
    """
    storageData = await batchGetItemStorage(userIdList, itemNames)
    return {
        userId: {itemName: (storage.amount if storage else 0) for itemName, storage in items.items()}
        for userId, items in storageData.items()
    }


async def batchGetTechLevels(userIdList, techNamePrefixes):
    """
    批量获取多个用户的多个科技等级
    返回: {userId: {techNamePrefix: level}}
    """
    result = {userId: {prefix: 0 for prefix in techNamePrefixes} for userId in userIdList}
    
    techItemNames = []
    for prefix in techNamePrefixes:
        items = await KusaItemList.filter(name__startswith=prefix).values_list('name', flat=True)
        techItemNames.extend(items)
    
    if not techItemNames:
        return result
    
    allTechStorages = await KusaItemStorage.filter(user_id__in=userIdList, item_id__in=techItemNames).prefetch_related('item').all()
    
    for storage in allTechStorages:
        userId = storage.user_id
        if userId not in result:
            continue
        itemName = storage.item.name
        for prefix in techNamePrefixes:
            if itemName.startswith(prefix):
                try:
                    levelStr = itemName[len(prefix):]
                    level = romanNumToInt(levelStr)
                    if level > result[userId][prefix]:
                        result[userId][prefix] = level
                except:
                    pass
    
    return result


async def batchChangeItemAmounts(updates):
    """
    批量更新物品数量
    updates: [(userId, itemName, changeAmount), ...]
    """
    if not updates:
        return
    
    itemNames = set(update[1] for update in updates)
    userIdList = set(update[0] for update in updates)
    
    items = await KusaItemList.filter(name__in=itemNames).all()
    itemNameToItem = {item.name: item for item in items}
    
    storages = await KusaItemStorage.filter(user_id__in=userIdList, item_id__in=itemNames).prefetch_related('item').all()
    storageMap = {}
    for storage in storages:
        key = (storage.user_id, storage.item.name)
        storageMap[key] = storage
    
    toCreate = []
    toZero = []
    skippedUserIds = set()

    for userId, itemName, changeAmount in updates:
        if changeAmount == 0:
            continue
        if itemName not in itemNameToItem:
            skippedUserIds.add(userId)
            continue

        item = itemNameToItem[itemName]
        key = (userId, itemName)
        storage = storageMap.get(key)

        if storage:
            newAmount = storage.amount + changeAmount
            if newAmount < 0:
                skippedUserIds.add(userId)
                continue
            # 列级累加，避免整行 save 覆盖并发变更的 allowUse/timeLimitTs
            await KusaItemStorage.filter(user_id=userId, item=item).update(
                amount=F('amount') + changeAmount)
            storage.amount = newAmount
            if newAmount == 0:
                toZero.append((userId, item))
        elif changeAmount > 0:
            unifiedUser = await user_db.getUnifiedUser(userId)
            toCreate.append(KusaItemStorage(user=unifiedUser, item=item, amount=changeAmount))

    if toCreate:
        await KusaItemStorage.bulk_create(toCreate)
    for userId, item in toZero:
        await KusaItemStorage.filter(user_id=userId, item=item, amount__lte=0).delete()

    return skippedUserIds
