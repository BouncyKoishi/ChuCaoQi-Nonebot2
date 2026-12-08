"""
A7 每日工业生产

批量结算逻辑在 core.services.IndustrialService.settle_all_daily()。
本 job 只做：调服务结算 + 按 env 决定是否发群公告（经 notifier 推 bot）+ 发日志群。
"""

import logging

from core.config import plugin_config
from core.services import IndustrialService
from scheduler import notifier

logger = logging.getLogger("scheduler.jobs.industrial")


async def daily_industrial():
    """每日工业运作（0:00）"""
    result = await IndustrialService.settle_all_daily()
    success_count = result.get('successCount', 0)
    failed_count = result.get('failedCount', 0)

    env = plugin_config.get('env', 'dev')
    if env == 'prod':
        main_group = plugin_config.get('group', {}).get('main')
        if failed_count == 0:
            main_message = result['signStr']
        elif success_count == 0:
            main_message = '今日工业结算失败，请联系管理员。'
        else:
            main_message = result['signStr'] + '\n部分用户结算失败，请联系管理员。'
        await notifier.notify_group(main_group, main_message)

    # 运行日志发往日志群（带成功/失败人数）
    if failed_count == 0:
        status = '完成'
    elif success_count == 0:
        status = '失败'
    else:
        status = '部分失败'
    log_group = plugin_config.get('group', {}).get('log')
    log_message = f'每日工业结算{status}：成功{success_count}人，失败{failed_count}人'
    if failed_count:
        log_message += '，请检查调度日志'
    await notifier.notify_group(log_group, log_message)

    logger.info('每日工业结算%s：成功%s人，失败%s人', status, success_count, failed_count)


def register(scheduler):
    """注册每日工业任务"""
    scheduler.add_job(
        daily_industrial, 'cron',
        hour=0, misfire_grace_time=None,
        id='industrial_daily', name='A7 每日工业生产',
    )
