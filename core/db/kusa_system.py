"""
生草系统数据库访问模块

负责KusaBase表（生草系统用户数据）及相关表的数据库操作
"""

import datetime
from typing import Dict, List, Optional
from tortoise.expressions import F, Q
from .models import KusaBase, KusaField, Flag, DonateRecord, TradeRecord, TransferRecord
from . import user as user_db


def get_now():
    """获取当前时间（带时区）"""
    return datetime.datetime.now().astimezone()


# ===== KusaUser 相关操作 =====

async def createKusaUser(userId, touchLastUseTime: bool = True):
    """创建生草系统用户

    官机账号未完成身份绑定前不创建生草账号（0 资源），
    绑定成功时由身份服务按绑定类型发放。
    """
    unifiedUser = await user_db.getUnifiedUser(userId)
    if not unifiedUser:
        return

    if unifiedUser.qqbotOpenid and not unifiedUser.realQQ:
        return
    
    kusaBase, created = await KusaBase.get_or_create(
        user=unifiedUser,
        defaults={'kusa': 10000, 'lastUseTime': get_now()}
    )
    
    if created:
        await KusaField.get_or_create(user=unifiedUser)
        from .kusa_item import changeItemAmount
        await changeItemAmount(userId, "草地", 1)
    else:
        # 仅更新最近使用时间：整行 save() 会把注册时读到的旧快照写回，
        # 并发场景下会覆盖同一事件里刚改好的 name / title
        # 已存在账号的登录路径不需要最近使用时间时传 False，避免每条消息都写库
        if touchLastUseTime:
            await KusaBase.filter(user_id=userId).update(lastUseTime=get_now())


async def getNameListByKusaUserId(userIdList):
    """批量获取用户名称列表"""
    from .user import getRealQQsByUserIds
    users = await KusaBase.filter(user_id__in=userIdList).values('user_id', 'name')
    user_ids = [user['user_id'] for user in users]
    qq_map = await getRealQQsByUserIds(user_ids)
    return {user['user_id']: (user['name'] if user['name'] else (qq_map.get(user['user_id']) or str(user['user_id']))) for user in users}


async def getKusaUser(userId) -> KusaBase:
    """获取生草系统用户"""
    return await KusaBase.filter(user_id=userId).first()


async def getAllKusaUser():
    """获取所有生草系统用户"""
    return await KusaBase.all()


async def changeKusaUserName(userId, newName):
    """修改用户名称（仅更新 name 列，避免整行回写覆盖并发写入）"""
    affected = await KusaBase.filter(user_id=userId).update(name=newName)
    return affected > 0


async def changeKusaUserTitle(userId, newTitle):
    """修改用户称号（仅更新 title 列，避免整行回写覆盖并发写入）"""
    affected = await KusaBase.filter(user_id=userId).update(title=newTitle)
    return affected > 0


async def clearKusaUserTitleIfMatches(userId, title):
    """仅当用户当前称号等于指定称号时清空（避免整行回写覆盖并发写入）"""
    affected = await KusaBase.filter(user_id=userId, title=title).update(title=None)
    return affected > 0


async def upgradeVipIfCurrent(userId, currentLevel, cost, type='kusa'):
    """仅当等级仍为 currentLevel 且资源足够时，同一条语句完成扣费与升级"""
    field = 'advKusa' if type == 'advKusa' else 'kusa'
    affected = await KusaBase.filter(
        user_id=userId, vipLevel=currentLevel, **{f'{field}__gte': cost}
    ).update(**{field: F(field) - cost}, vipLevel=currentLevel + 1)
    return affected > 0


async def changeKusa(userId, changeAmount):
    """修改用户草数量（原子操作）"""
    affected = await KusaBase.filter(user_id=userId).update(kusa=F('kusa') + changeAmount)
    return affected > 0


async def changeAdvKusa(userId, changeAmount):
    """修改用户草之精华数量（原子操作）"""
    affected = await KusaBase.filter(user_id=userId).update(advKusa=F('advKusa') + changeAmount)
    return affected > 0


async def deductKusa(userId, amount, type='kusa'):
    """原子化余额检查+扣减，余额不足时返回False"""
    if type == 'advKusa':
        affected = await KusaBase.filter(user_id=userId, advKusa__gte=amount).update(advKusa=F('advKusa') - amount)
    else:
        affected = await KusaBase.filter(user_id=userId, kusa__gte=amount).update(kusa=F('kusa') - amount)
    return affected > 0


async def changeKusaAndAdvKusa(userId, kusaChange, advKusaChange):
    """同时修改用户的草和草之精华（原子操作）"""
    affected = await KusaBase.filter(user_id=userId).update(
        kusa=F('kusa') + kusaChange,
        advKusa=F('advKusa') + advKusaChange
    )
    if affected > 0:
        return await getKusaUser(userId)
    return None


async def batchChangeKusa(updates):
    """
    批量更新用户的草数量（原子操作）
    updates: {userId: changeAmount, ...}
    """
    if not updates:
        return

    for userId, changeAmount in updates.items():
        await KusaBase.filter(user_id=userId).update(kusa=F('kusa') + changeAmount)


async def batchChangeAdvKusa(updates):
    """
    批量更新用户的草之精华数量（原子操作）
    updates: {userId: changeAmount, ...}
    """
    if not updates:
        return

    for userId, changeAmount in updates.items():
        await KusaBase.filter(user_id=userId).update(advKusa=F('advKusa') + changeAmount)


async def batchGetKusaUserVipLevels(userIdList):
    """
    批量获取用户的VIP等级
    返回: {userId: vipLevel}
    """
    users = await KusaBase.filter(user_id__in=userIdList).values('user_id', 'vipLevel')
    return {user['user_id']: user['vipLevel'] for user in users}


# ===== Flag 相关操作 =====

async def getFlagValue(userId, flagName):
    """获取标志值"""
    flag = await Flag.filter(name=flagName, ownerId=userId).first()
    if not flag:
        flag = await Flag.filter(name=flagName, forAll=True).first()
    if not flag:
        raise Exception("Config Error: 读取时错误，无该参数信息")
    return flag.value


async def setFlag(userId, flagName, value):
    """设置标志值"""
    existFlag = await Flag.filter(name=flagName, ownerId=userId).first()
    if existFlag:
        existFlag.value = value
        await existFlag.save()
    else:
        publicFlag = await Flag.filter(name=flagName, forAll=True).first()
        if not publicFlag:
            raise Exception("Config Error: 新增时错误，无此公共参数")
        await Flag.create(name=flagName, ownerId=userId, value=value, forAll=False)


async def getFlagList():
    """获取所有公共标志列表"""
    return await Flag.filter(forAll=True).all()


# ===== DonateRecord 相关操作 =====

async def getDonateRecords(userId=None, year=None):
    """获取捐赠记录"""
    if userId:
        if year:
            return await DonateRecord.filter(user_id=userId).filter(donateDate__contains=year).order_by('donateDate')
        return await DonateRecord.filter(user_id=userId).order_by('donateDate')
    if year:
        return await DonateRecord.filter(donateDate__contains=year).order_by('donateDate')
    return await DonateRecord.all()


async def getDonateAmount(userId=None, year=None):
    """获取捐赠金额"""
    records = await getDonateRecords(userId, year)
    return sum([record.amount for record in records])


async def getDonateRank(userId=None, year=None):
    """获取捐赠排行"""
    records = await getDonateRecords(userId, year)
    groupedRecords = {}
    for record in records:
        groupedRecords.setdefault(record.user_id, []).append(record.amount)
    donates = {userId: sum(amounts) for userId, amounts in groupedRecords.items()}
    donateRank = dict(sorted(donates.items(), key=lambda item: item[1], reverse=True))
    return donateRank


async def setDonateRecord(userId, amount, source):
    """设置捐赠记录"""
    now = datetime.datetime.now()
    donateDate = now.strftime('%Y-%m-%d')
    unifiedUser = await user_db.getUnifiedUser(userId)
    await DonateRecord.create(user=unifiedUser, amount=amount, donateDate=donateDate, source=source)


async def removeDonateRecord(recordId):
    """删除单条捐赠记录，返回 (记录, 删除前累计, 删除后累计)

    记录不存在时返回 (None, 0, 0)。必须在调用方事务内执行。
    """
    record = await DonateRecord.filter(id=recordId).first()
    if not record:
        return None, 0, 0
    old_total = await getDonateAmount(record.user_id)
    await record.delete()
    new_total = await getDonateAmount(record.user_id)
    return record, old_total, new_total


# ===== TradeRecord 相关操作 =====

async def getTradeRecord(userId=None, tradeType=None, gainItemName=None, costItemName=None, startTime=None, endTime=None):
    """获取交易记录；传入时间范围时按左闭右开区间 [startTime, endTime) 过滤。"""
    query = TradeRecord.all()
    if userId:
        query = query.filter(user_id=userId)
    if tradeType:
        query = query.filter(tradeType=tradeType)
    if gainItemName:
        query = query.filter(gainItemName=gainItemName)
    if costItemName:
        query = query.filter(costItemName=costItemName)
    if startTime:
        query = query.filter(timestamp__gte=startTime)
    if endTime:
        query = query.filter(timestamp__lt=endTime)
    return await query.order_by('timestamp').all()


async def getAllTradeRecordsByCostItem(costItemName: str):
    """获取所有指定消耗物品的交易记录"""
    return await TradeRecord.filter(costItemName=costItemName).all()


async def setTradeRecord(userId, tradeType, gainItemAmount, gainItemName, costItemAmount, costItemName, detail=None):
    """设置交易记录"""
    if gainItemAmount == 0 and costItemAmount == 0:
        return
    timestamp = datetime.datetime.now().timestamp()
    unifiedUser = await user_db.getUnifiedUser(userId)
    await TradeRecord.create(user=unifiedUser, tradeType=tradeType, detail=detail, timestamp=timestamp,
                             gainItemAmount=gainItemAmount, gainItemName=gainItemName,
                             costItemAmount=costItemAmount, costItemName=costItemName)


# ===== TransferRecord 相关操作 =====

async def setTransferRecord(fromUserId, toUserId, tradeType, itemName, amount):
    """写入转让记录（同时记录转让方与接收方）"""
    fromUser = await user_db.getUnifiedUser(fromUserId)
    toUser = await user_db.getUnifiedUser(toUserId)
    if not fromUser or not toUser:
        return
    timestamp = datetime.datetime.now().timestamp()
    await TransferRecord.create(fromUser=fromUser, toUser=toUser, tradeType=tradeType,
                                itemName=itemName, amount=amount, timestamp=timestamp)


async def getTransferRecords(userId=None, fromUserId=None, toUserId=None, tradeType=None,
                             limit=None, offset=None):
    """按条件获取转让记录，按时间倒序返回

    Args:
        userId: 同时匹配转出与转入的记录
        fromUserId / toUserId: 仅匹配转出方 / 接收方
        tradeType: '草' 或 '物品'
        limit / offset: 分页参数，limit 为 None 时不限制
    """
    query = TransferRecord.all()
    if userId:
        # 同时匹配转出与转入
        query = query.filter(Q(fromUser_id=userId) | Q(toUser_id=userId))
    if fromUserId:
        query = query.filter(fromUser_id=fromUserId)
    if toUserId:
        query = query.filter(toUser_id=toUserId)
    if tradeType:
        query = query.filter(tradeType=tradeType)
    query = query.order_by('-timestamp')
    if limit is not None:
        query = query.offset(offset or 0).limit(limit)
    return await query


async def countTransferRecords(userId=None, fromUserId=None, toUserId=None, tradeType=None):
    """统计符合条件的转让记录数量（分页用）"""
    query = TransferRecord.all()
    if userId:
        query = query.filter(Q(fromUser_id=userId) | Q(toUser_id=userId))
    if fromUserId:
        query = query.filter(fromUser_id=fromUserId)
    if toUserId:
        query = query.filter(toUser_id=toUserId)
    if tradeType:
        query = query.filter(tradeType=tradeType)
    return await query.count()
