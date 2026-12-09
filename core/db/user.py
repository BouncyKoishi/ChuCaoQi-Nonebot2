"""
用户数据访问模块

专门负责UnifiedUser表的所有数据库操作
"""

import datetime
from typing import Optional, List, Dict
from tortoise.expressions import Q
from .models import (
    UnifiedUser, GroupMapping, IdentityBindRequest,
    KusaBase, KusaField, KusaHistory, DrawItemStorage,
    KusaItemStorage, ChatUser, ChatRole, DonateRecord, TradeRecord,
    Flag, PageView, TransferRecord, WorkOrder, DrawItemList,
)


# ===== 查询类函数 =====

async def getUnifiedUser(userId: int) -> Optional[UnifiedUser]:
    """通过ID获取UnifiedUser"""
    return await UnifiedUser.filter(id=userId).first()


async def getUnifiedUserByRealQQ(realQQ: str) -> Optional[UnifiedUser]:
    """通过realQQ获取UnifiedUser"""
    return await UnifiedUser.filter(realQQ=realQQ).first()


async def getUnifiedUserByQQBotOpenid(openid: str) -> Optional[UnifiedUser]:
    """通过qqbotOpenid获取UnifiedUser"""
    return await UnifiedUser.filter(qqbotOpenid=openid).first()


async def getUnifiedUserByWebToken(token: str) -> Optional[UnifiedUser]:
    """通过webToken获取UnifiedUser"""
    return await UnifiedUser.filter(webToken=token).first()


async def getUnifiedUserBySessionToken(token: str) -> Optional[UnifiedUser]:
    """通过sessionToken获取UnifiedUser"""
    return await UnifiedUser.filter(sessionToken=token).first()


async def updateUnifiedUserSessionToken(
    user: UnifiedUser, token: str, expires_at: datetime.datetime
) -> None:
    """写入Web会话token（仅更新会话列）"""
    user.sessionToken = token
    user.sessionTokenExpiresAt = expires_at
    await user.save(update_fields=['sessionToken', 'sessionTokenExpiresAt', 'updatedAt'])


async def clearUnifiedUserSessionToken(token: str) -> int:
    """清除指定sessionToken对应的会话，返回影响行数

    按 token 条件更新：若会话已被并发登录替换，则不会误清新会话。
    """
    return await UnifiedUser.filter(sessionToken=token).update(
        sessionToken=None,
        sessionTokenExpiresAt=None,
        updatedAt=datetime.datetime.now(datetime.timezone.utc),
    )


async def getUnifiedUsersByIds(userIds: List[int]) -> List[UnifiedUser]:
    """批量通过ID列表获取UnifiedUser"""
    if not userIds:
        return []
    return await UnifiedUser.filter(id__in=userIds).all()


async def getRealQQByUserId(userId: int) -> Optional[str]:
    """通过用户ID获取真实QQ号"""
    unified_user = await UnifiedUser.filter(id=userId).first()
    return unified_user.realQQ if unified_user else None


async def getRealQQsByUserIds(userIds: List[int]) -> Dict[int, Optional[str]]:
    """批量通过用户ID获取真实QQ号"""
    if not userIds:
        return {}
    unified_users = await UnifiedUser.filter(id__in=userIds).all()
    return {u.id: u.realQQ for u in unified_users}


async def getAllRobotUsers() -> List[UnifiedUser]:
    """获取所有机器人用户"""
    return await UnifiedUser.filter(isRobot=True).all()


async def getUnifiedUserByPlatform(platform: str, platform_id: str) -> Optional[UnifiedUser]:
    """
    通过平台类型和平台ID获取UnifiedUser
    
    Args:
        platform: 平台类型，"onebot" 或 "qqbot"
        platform_id: 平台用户ID
    """
    if platform == "onebot":
        return await getUnifiedUserByRealQQ(platform_id)
    elif platform == "qqbot":
        return await getUnifiedUserByQQBotOpenid(platform_id)
    return None


# ===== 创建类函数 =====

async def createUnifiedUserForOnebot(realQQ: str) -> UnifiedUser:
    """为OneBot平台创建UnifiedUser（如果已存在则返回现有用户）"""
    user, _ = await UnifiedUser.get_or_create(realQQ=realQQ)
    return user


async def createUnifiedUserForQQBot(openid: str) -> UnifiedUser:
    """为QQBot平台创建UnifiedUser（如果已存在则返回现有用户）"""
    user, _ = await UnifiedUser.get_or_create(qqbotOpenid=openid)
    return user


# ===== 更新类函数 =====

async def saveUnifiedUser(user: UnifiedUser, fields: Optional[List[str]] = None) -> None:
    """保存UnifiedUser的更改

    fields 指定时仅更新这些列（避免整行回写覆盖并发写入的其它字段）。
    """
    if fields:
        await user.save(update_fields=[*fields, 'updatedAt'])
    else:
        await user.save()


async def updateUnifiedUserWebToken(user: UnifiedUser, token: Optional[str]) -> None:
    """
    更新用户的webToken

    Args:
        user: UnifiedUser对象
        token: webToken，为None时表示清除token
    """
    user.webToken = token
    if token:
        # 使用带时区的当前时间（项目 use_tz=True，避免写入 naive 时间）
        user.webTokenCreatedAt = datetime.datetime.now().astimezone()
    else:
        user.webTokenCreatedAt = None
    await user.save(update_fields=['webToken', 'webTokenCreatedAt', 'updatedAt'])


async def updateRealQQIfExpected(userId: int, newRealQQ: str, oldRealQQ: Optional[str] = None) -> int:
    """条件更新 realQQ，返回受影响行数

    oldRealQQ 为 None 表示仅当账号尚未绑定 QQ 时才写入；否则仅当当前值等于 oldRealQQ 时写入。
    """
    query = UnifiedUser.filter(id=userId)
    if oldRealQQ is None:
        query = query.filter(realQQ__isnull=True)
    else:
        query = query.filter(realQQ=oldRealQQ)
    return await query.update(
        realQQ=newRealQQ,
        updatedAt=datetime.datetime.now().astimezone(),
    )


# ===== 删除类函数 =====

async def deleteUnifiedUser(user: UnifiedUser) -> None:
    """删除UnifiedUser"""
    await user.delete()


async def deleteUserOwnedData(userId: int) -> None:
    """删除用户在业务表中的全部数据（不含 UnifiedUser 本身）"""
    await KusaBase.filter(user_id=userId).delete()
    await KusaField.filter(user_id=userId).delete()
    await KusaHistory.filter(user_id=userId).delete()
    await DrawItemStorage.filter(user_id=userId).delete()
    await KusaItemStorage.filter(user_id=userId).delete()
    await ChatUser.filter(user_id=userId).delete()
    await ChatRole.filter(user_id=userId).delete()
    await DonateRecord.filter(user_id=userId).delete()
    await TradeRecord.filter(user_id=userId).delete()
    await Flag.filter(ownerId=userId).delete()
    await PageView.filter(userId=userId).delete()


async def migrateSourceOwnership(sourceId: int, targetId: int) -> None:
    """账号合并前迁移归属数据

    - 转让记录保留，双方显式置 NULL，避免 target 账实不符
    - 工单 / 自制物品的作者改挂 target
    - 个人配置与访问记录随临时账号删除
    """
    await TransferRecord.filter(fromUser_id=sourceId).update(fromUser_id=None)
    await TransferRecord.filter(toUser_id=sourceId).update(toUser_id=None)
    await WorkOrder.filter(authorId=sourceId).update(authorId=targetId)
    await DrawItemList.filter(authorId=sourceId).update(authorId=targetId)
    await Flag.filter(ownerId=sourceId).delete()
    await PageView.filter(userId=sourceId).delete()


async def rejectPendingBindRequestsBySource(sourceId: int, sourceOpenid: Optional[str]) -> int:
    """驳回指定账号发起的待处理绑定申请，返回处理条数"""
    condition = Q(sourceUserId=sourceId)
    if sourceOpenid:
        condition |= Q(qqbotOpenid=sourceOpenid)
    return await IdentityBindRequest.filter(status='pending').filter(condition).update(
        status='rejected',
        note='发起账号已合并',
        reviewedAt=datetime.datetime.now().astimezone(),
    )


# ===== 身份绑定申请 =====

async def getIdentityBindRequest(requestId: int) -> Optional[IdentityBindRequest]:
    return await IdentityBindRequest.filter(id=requestId).first()


async def getPendingBindRequestByOpenid(openid: str) -> Optional[IdentityBindRequest]:
    """同一 openid 只允许一条 pending"""
    return await IdentityBindRequest.filter(
        qqbotOpenid=str(openid), status='pending'
    ).order_by('-id').first()


async def getPendingBindRequestsByTargetQQ(targetQQ: str) -> List[IdentityBindRequest]:
    return await IdentityBindRequest.filter(
        targetQQ=str(targetQQ), status='pending'
    ).all()


async def getPendingBindRequests() -> List[IdentityBindRequest]:
    return await IdentityBindRequest.filter(status='pending').order_by('-id').all()


async def createIdentityBindRequest(
    qqbotOpenid: str,
    sourceUserId: Optional[int],
    targetQQ: str,
    bindType: str,
) -> IdentityBindRequest:
    return await IdentityBindRequest.create(
        qqbotOpenid=str(qqbotOpenid),
        sourceUserId=sourceUserId,
        targetQQ=str(targetQQ),
        bindType=bindType,
    )


async def updateIdentityBindRequest(
    request: IdentityBindRequest,
    status: str,
    note: Optional[str] = None,
    require_pending: bool = False,
) -> int:
    """更新绑定申请状态，返回受影响行数

    require_pending=True 时仅在仍为 pending 时更新，用于抢占处理权；
    返回 0 表示该申请已被其它请求处理。
    """
    query = IdentityBindRequest.filter(id=request.id)
    if require_pending:
        query = query.filter(status='pending')
    return await query.update(
        status=status,
        note=note,
        reviewedAt=datetime.datetime.now().astimezone(),
    )


# ===== 身份字段（realQQ / qqbotOpenid）=====

IDENTITY_FIELDS = ('realQQ', 'qqbotOpenid')


async def getUnifiedUserByIdentityValue(field: str, value: str, exclude_id: Optional[int] = None) -> Optional[UnifiedUser]:
    """按身份字段查重，exclude_id 用于修改场景排除自身"""
    if field not in IDENTITY_FIELDS or not value:
        return None
    query = UnifiedUser.filter(**{field: str(value)})
    if exclude_id is not None:
        query = query.exclude(id=exclude_id)
    return await query.first()


async def setUnifiedUserIdentityField(user: UnifiedUser, field: str, value: str) -> None:
    if field not in IDENTITY_FIELDS:
        raise ValueError(f'非法身份字段: {field}')
    setattr(user, field, str(value))
    await user.save(update_fields=[field, 'updatedAt'])


async def clearUnifiedUserIdentityField(user: UnifiedUser, field: str) -> None:
    if field not in IDENTITY_FIELDS:
        raise ValueError(f'非法身份字段: {field}')
    setattr(user, field, None)
    await user.save(update_fields=[field, 'updatedAt'])


# ===== GroupMapping 相关函数 =====

async def getGroupMappingByOnebotGroupId(onebotGroupId: str) -> Optional[GroupMapping]:
    """通过 OneBot 群 ID（QQ 群号）获取群映射"""
    return await GroupMapping.filter(onebotGroupId=str(onebotGroupId)).first()


async def getGroupMappingByQqbotGroupOpenid(qqbotGroupOpenid: str) -> Optional[GroupMapping]:
    """通过官方 Bot 群 OpenId 获取群映射"""
    return await GroupMapping.filter(qqbotGroupOpenid=str(qqbotGroupOpenid)).first()


async def getAllGroupMappings() -> List[GroupMapping]:
    """获取全部群映射"""
    return await GroupMapping.all()


async def upsertGroupMapping(onebotGroupId: str, qqbotGroupOpenid: str) -> GroupMapping:
    """建立或覆盖 openid -> QQ 群号 的映射

    onebotGroupId 与 qqbotGroupOpenid 都有唯一约束，写入前先解除另一条
    记录对目标 QQ 群号的占用，避免唯一约束冲突。
    """
    onebotGroupId = str(onebotGroupId)
    qqbotGroupOpenid = str(qqbotGroupOpenid)

    occupied = await GroupMapping.filter(onebotGroupId=onebotGroupId).first()
    if occupied and occupied.qqbotGroupOpenid != qqbotGroupOpenid:
        occupied.onebotGroupId = None
        await occupied.save()

    mapping = await GroupMapping.filter(qqbotGroupOpenid=qqbotGroupOpenid).first()
    if mapping:
        mapping.onebotGroupId = onebotGroupId
    else:
        mapping = GroupMapping(
            qqbotGroupOpenid=qqbotGroupOpenid,
            onebotGroupId=onebotGroupId,
        )
    await mapping.save()
    return mapping


async def updateUnifiedUserMarks(userId: int, isRobot: bool, relatedUserId: Optional[int]) -> bool:
    """仅更新后台标记字段，避免整行回写覆盖并发写入的身份/会话字段"""
    affected = await UnifiedUser.filter(id=userId).update(
        isRobot=isRobot,
        relatedUserId=relatedUserId,
        updatedAt=datetime.datetime.now().astimezone(),
    )
    return affected > 0


async def getSuperAdmins() -> List[UnifiedUser]:
    return await UnifiedUser.filter(isSuperAdmin=True).all()


async def updateBindRequestCardMessageId(requestId: int, cardMessageId: str) -> bool:
    affected = await IdentityBindRequest.filter(id=requestId).update(cardMessageId=cardMessageId)
    return affected > 0
