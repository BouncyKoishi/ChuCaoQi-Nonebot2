import datetime
from typing import Optional
from tortoise import Tortoise
from tortoise.expressions import F
from .models import KusaField, KusaHistory
from .kusa_system import get_now
from . import user as user_db


async def getKusaField(userId) -> KusaField:
    return await KusaField.filter(user_id=userId).first()


async def createKusaField(userId, soilCapacity=25, defaultKusaType='草') -> Optional[KusaField]:
    """创建田地；用户不存在返回 None

    用 get_or_create 兜底重复创建（bot 与 web 是两个进程，
    getKusaField() 未命中即建田存在 TOCTOU）。
    """
    user = await user_db.getUnifiedUser(userId)
    if not user:
        return None
    field, _ = await KusaField.get_or_create(
        user=user,
        defaults={'soilCapacity': soilCapacity, 'defaultKusaType': defaultKusaType},
    )
    return field


async def batchGetKusaField(userIdList):
    """
    批量获取多个用户的田地信息
    返回: {userId: KusaField}
    """
    fields = await KusaField.filter(user_id__in=userIdList).all()
    return {field.user_id: field for field in fields}


async def batchKusaSoilUseUp(userIdList):
    """
    批量消耗所有用户的承载力
    返回: {userId: usedCapacity}
    """
    fields = await KusaField.filter(user_id__in=userIdList).all()
    result = {}
    for field in fields:
        result[field.user_id] = field.soilCapacity
        field.soilCapacity = 0
    if fields:
        await KusaField.bulk_update(fields, ['soilCapacity'])
    return result


async def getAllKusaField(onlyFinished=False, onlySoilNotBest=False):
    if onlyFinished:
        nowTimestamp = datetime.datetime.now().timestamp()
        return await KusaField.filter(kusaFinishTs__lt=nowTimestamp).all()
    if onlySoilNotBest:
        return await KusaField.filter(soilCapacity__lt=25).all()
    return await KusaField.all()


async def kusaStartGrowing(userId, kusaFinishTs, usingKela, biogasEffect, kusaType, plantCosting, weedCosting,
                           isPrescient, overloadOnHarvest, isMirroring):
    affected = await KusaField.filter(user_id=userId).update(
        kusaFinishTs=kusaFinishTs,
        isUsingKela=usingKela,
        isPrescient=isPrescient,
        isMirroring=isMirroring,
        biogasEffect=biogasEffect,
        kusaType=kusaType,
        weedCosting=weedCosting,
        soilCapacity=F('soilCapacity') - plantCosting,
        overloadOnHarvest=overloadOnHarvest,
        lastUseTime=get_now(),
    )
    return affected > 0


async def updateKusaResult(userId, kusaResult, advKusaResult):
    affected = await KusaField.filter(user_id=userId).update(
        kusaResult=kusaResult,
        advKusaResult=advKusaResult,
    )
    return affected > 0


async def updateDefaultKusaType(userId, kusaType):
    affected = await KusaField.filter(user_id=userId).update(defaultKusaType=kusaType)
    return affected > 0


async def kusaStopGrowing(field: KusaField, force=False):
    update_kwargs = dict(
        weedCosting=0,
        kusaFinishTs=None,
        isUsingKela=False,
        isPrescient=False,
        isMirroring=False,
        overloadOnHarvest=False,
        biogasEffect=1.0,
        kusaResult=0,
        advKusaResult=0,
        kusaType=None,
        lastUseTime=get_now(),
    )
    if force:
        update_kwargs['soilCapacity'] = F('soilCapacity') - field.weedCosting
    affected = await KusaField.filter(user_id=field.user_id).update(**update_kwargs)
    return affected > 0


async def kusaSoilRecover(userId, recoveryAmount=1):
    affected = await KusaField.filter(user_id=userId).update(
        soilCapacity=F('soilCapacity') + recoveryAmount
    )
    if not affected:
        return False
    await KusaField.filter(user_id=userId, soilCapacity__gt=25).update(soilCapacity=25)
    kusaField = await getKusaField(userId)
    return bool(kusaField and kusaField.soilCapacity == 25)


async def kusaSoilUseUp(userId):
    kusaField = await getKusaField(userId)
    if not kusaField:
        return 0
    await KusaField.filter(user_id=userId).update(soilCapacity=0)
    return kusaField.soilCapacity


async def kusaHistoryAdd(field: KusaField):
    createTimeTs = datetime.datetime.now().timestamp()
    unifiedUser = await user_db.getUnifiedUser(field.user_id)
    await KusaHistory.create(user=unifiedUser, kusaType=field.kusaType, createTimeTs=createTimeTs,
                             kusaResult=field.kusaResult, advKusaResult=field.advKusaResult)


async def kusaHistoryReport(userId, endTime: datetime.datetime = None, interval=None):
    conn = Tortoise.get_connection('default')
    if endTime is not None and interval is not None:
        startTime = endTime - datetime.timedelta(seconds=interval)
        rows = await conn.execute_query_dict('''
                SELECT
                    count(*) AS count,
                    COALESCE(sum(kusaResult), 0) AS sumKusa,
                    COALESCE(avg(kusaResult), 0) AS avgKusa,
                    COALESCE(sum(advKusaResult), 0) AS sumAdvKusa,
                    COALESCE(avg(advKusaResult), 0) AS avgAdvKusa
                FROM
                    KusaHistory
                WHERE
                    userId = ? AND createTimeTs < ? AND createTimeTs > ?
            ''', [userId, endTime.timestamp(), startTime.timestamp()])
    else:
        rows = await conn.execute_query_dict('''
                SELECT
                    count(*) AS count,
                    COALESCE(sum(kusaResult), 0) AS sumKusa,
                    COALESCE(avg(kusaResult), 0) AS avgKusa,
                    COALESCE(sum(advKusaResult), 0) AS sumAdvKusa,
                    COALESCE(avg(advKusaResult), 0) AS avgAdvKusa
                FROM
                    KusaHistory
                WHERE
                    userId = ?
            ''', [userId])
    return rows[0] if rows else {"count": 0, "sumKusa": 0, "sumAdvKusa": 0, "avgKusa": 0, "avgAdvKusa": 0}


async def getKusaHistory(startTimeTs: float):
    """获取指定时间戳之后的生草历史记录"""
    return await KusaHistory.filter(createTimeTs__gte=startTimeTs).all()


async def getRecentKusaHistory(userId, limit: int):
    rows = await KusaHistory.filter(user_id=userId).order_by('-createTimeTs').limit(limit)
    return rows


async def kusaHistoryTotalReport(interval=None, endTime: datetime.datetime = None):
    conn = Tortoise.get_connection('default')
    if interval is not None and endTime is not None:
        startTime = endTime - datetime.timedelta(seconds=interval)
        rows = await conn.execute_query_dict('''
            SELECT
                count(*) AS count,
                COALESCE(sum(kusaResult), 0) AS sumKusa,
                COALESCE(sum(advKusaResult), 0) AS sumAdvKusa
            FROM
                KusaHistory
            WHERE
                createTimeTs < ? AND createTimeTs > ?
        ''', [endTime.timestamp(), startTime.timestamp()])
    else:
        rows = await conn.execute_query_dict('''
            SELECT
                count(*) AS count,
                COALESCE(sum(kusaResult), 0) AS sumKusa,
                COALESCE(sum(advKusaResult), 0) AS sumAdvKusa
            FROM
                KusaHistory
        ''', [])
    return rows[0] if rows else {"count": 0, "sumKusa": 0, "sumAdvKusa": 0}


async def kusaFarmChampion(endTime: datetime.datetime = None, interval: int = 86400):
    if endTime is None:
        endTime = datetime.datetime.now()
    startTime = endTime - datetime.timedelta(seconds=interval)

    async def executeChampionQuery(conn, select: str, orderBy: str):
        rows = await conn.execute_query_dict(f'''
                SELECT
                    userId,
                    {select}
                FROM
                    KusaHistory
                WHERE
                    createTimeTs < ? AND createTimeTs > ?
                GROUP BY
                    userId
                ORDER BY
                    {orderBy} DESC
            ''', [endTime.timestamp(), startTime.timestamp()])
        return rows[0] if rows else None

    conn = Tortoise.get_connection('default')
    maxTimes = await executeChampionQuery(conn, "count(*) AS count", "count")
    maxKusa = await executeChampionQuery(conn, "sum(kusaResult) AS sumKusa", "sumKusa")
    maxAdvKusa = await executeChampionQuery(conn, "sum(advKusaResult) AS sumAdvKusa", "sumAdvKusa")
    maxAvgAdvKusa = await executeChampionQuery(conn, "avg(advKusaResult) AS avgAdvKusa", "avgAdvKusa")
    maxOnceAdvKusa = await executeChampionQuery(conn, "max(advKusaResult) AS maxAdvKusa", "maxAdvKusa")
    return maxTimes, maxKusa, maxAdvKusa, maxAvgAdvKusa, maxOnceAdvKusa


async def kusaOnceRanking(userId=None, limit=25):
    if userId:
        return await KusaHistory.filter(user_id=userId).order_by('-kusaResult').limit(limit)
    return await KusaHistory.all().order_by('-kusaResult').limit(limit)


async def kusaAdvOnceRanking(userId=None, limit=25):
    if userId:
        return await KusaHistory.filter(user_id=userId).order_by('-advKusaResult').limit(limit)
    return await KusaHistory.all().order_by('-advKusaResult').limit(limit)
