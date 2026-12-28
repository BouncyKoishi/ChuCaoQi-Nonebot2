"""
A5 G值波动 / A6 G周期重置

- A5：生成新 G 值入库。G市图不在 scheduler 生成——bot 侧 G线图命令按需现算
- A6：重置日 23:45 单事务结算持有 G 或扭秤装置的活跃用户并开启新周期；23:50 发周期总结（含收盘价图）
  群通知经 notifier 推 bot 转发（send_group 动作）
"""

import asyncio
import base64
import io
import logging

import matplotlib
matplotlib.use('Agg')
from matplotlib import pyplot as plt
from tortoise.exceptions import OperationalError

import core.db.g_value as g_value_db
from core.config import plugin_config
from core.services import GMarketService
from scheduler import notifier

logger = logging.getLogger("scheduler.jobs.gmarket")

RESET_MAX_ATTEMPTS = 3
RESET_RETRY_DELAY_SECONDS = 0.5


async def _notify_g_reset_failure_to_log_group():
    """技术性失败提示只发日志群，主群保持安静。"""
    log_group = plugin_config.get('group', {}).get('log')
    try:
        await notifier.notify_group(
            log_group,
            'G周期重置失败：整笔事务已回滚，本次未推进新周期，请检查调度日志。'
        )
    except Exception:
        logger.exception('G周期重置失败提示发送到日志群失败')


async def g_change():
    """G值变化（每 30 分钟，整点/半点触发）"""
    g_values = await g_value_db.getLatestGValues()

    new_values = GMarketService.get_new_g_values({
        'east': g_values.eastValue,
        'south': g_values.southValue,
        'north': g_values.northValue,
        'zhuhai': g_values.zhuhaiValue,
        'shenzhen': g_values.shenzhenValue
    })

    await g_value_db.addNewGValue(
        g_values.cycle, g_values.turn + 1,
        new_values['east'], new_values['south'], new_values['north'],
        new_values['zhuhai'], new_values['shenzhen']
    )

    logger.info(
        f"G值已更新，新的值为：东{new_values['east']} 南{new_values['south']} "
        f"北{new_values['north']} 珠{new_values['zhuhai']} 深{new_values['shenzhen']}"
    )


async def g_reset():
    """G周期重置（重置日 23:45）：单事务结算活跃用户并开启新周期。

    只处理持有正数 G 或扭秤装置的用户；结算、发流水、扭秤创造与写入新周期共用
    一个事务，任何异常都会整笔回滚，随后仅在本进程内重试整个事务。不会留下
    “部分用户已结算、新周期未开启”的中间状态。
    """
    if not GMarketService.reset_date_check():
        return

    g_values = await g_value_db.getLatestGValues()
    if not g_values:
        logger.error('G周期重置失败：没有G值记录')
        return

    if GMarketService.is_g_cycle_opened_today(g_values):
        logger.info('今日已开启新G周期，跳过重复重置')
        return

    actions = None
    for attempt in range(1, RESET_MAX_ATTEMPTS + 1):
        try:
            actions = await GMarketService.reset_g_cycle_atomic(g_values)
            break
        except Exception as error:
            error_text = str(error).lower()
            retryable = isinstance(error, OperationalError) and (
                'locked' in error_text or 'busy' in error_text
            )
            if not retryable or attempt >= RESET_MAX_ATTEMPTS:
                logger.exception('G周期重置失败，整笔事务已回滚，本次未推进新周期')
                await _notify_g_reset_failure_to_log_group()
                raise
            logger.warning(
                'G周期重置遇到数据库写锁，整笔事务已回滚，将进行第%d次内存重试：%s',
                attempt + 1, error
            )
            await asyncio.sleep(RESET_RETRY_DELAY_SECONDS)

    success_count = len(actions)
    for action in actions:
        userId = action['userId']
        if action['grassFromG'] > 0:
            logger.info(f'用户{userId}的G已经兑换为{action["grassFromG"]}草')
        creator_result = action['creator']
        if creator_result.get('success'):
            logger.info(
                f"用户{userId}的扭秤装置已运作，创造了{creator_result['amount']}个{creator_result['area']}G"
            )

    main_group = plugin_config.get('group', {}).get('main')
    main_message = '新的G周期开始了！上个周期的G已经自动兑换为草。'
    await notifier.notify_group(main_group, main_message)

    log_group = plugin_config.get('group', {}).get('log')
    log_message = f'G周期重置完成：已结算活跃账号{success_count}人（仅处理持有G或扭秤装置的账号），其余账号已跳过。'
    await notifier.notify_group(log_group, log_message)


def _get_g_values_col_map(g_values_list):
    """获取G值列映射"""
    col_map = {'eastValue': [], 'southValue': [], 'northValue': [], 'zhuhaiValue': [], 'shenzhenValue': []}
    for g_values in g_values_list:
        col_map['eastValue'].append(g_values.eastValue)
        col_map['southValue'].append(g_values.southValue)
        col_map['northValue'].append(g_values.northValue)
        col_map['zhuhaiValue'].append(g_values.zhuhaiValue)
        col_map['shenzhenValue'].append(g_values.shenzhenValue)
    return col_map


def _create_g_pic_all(g_values_col_map) -> bytes:
    """创建所有校区G线图"""
    buf = io.BytesIO()
    plt.plot(list(map(lambda x: x / GMarketService.START_VALUE_MAP['东'], g_values_col_map['eastValue'])), label='East')
    plt.plot(list(map(lambda x: x / GMarketService.START_VALUE_MAP['南'], g_values_col_map['southValue'])), label='South')
    plt.plot(list(map(lambda x: x / GMarketService.START_VALUE_MAP['北'], g_values_col_map['northValue'])), label='North')
    plt.plot(list(map(lambda x: x / GMarketService.START_VALUE_MAP['珠'], g_values_col_map['zhuhaiValue'])), label='Zhuhai')
    plt.plot(list(map(lambda x: x / GMarketService.START_VALUE_MAP['深'], g_values_col_map['shenzhenValue'])), label='Shenzhen')
    plt.xticks([])
    plt.yscale('log')
    plt.legend()
    plt.savefig(buf, format='png')
    plt.close()
    return buf.getvalue()


async def g_reset_summary():
    """G周期重置总结（重置日 23:50）：G神盈亏 + 收盘价 + 上周期G线图"""
    if not GMarketService.reset_date_check():
        return

    main_group = plugin_config.get('group', {}).get('main')

    summary_result = await GMarketService.get_cycle_summary()

    if summary_result['has_records']:
        output_str = (f"上周期的G神为 {summary_result['max_display_name']} 和 {summary_result['min_display_name']}：\n"
                     f"{summary_result['max_display_name']}在G市盈利{summary_result['max_profit']:,}草\n"
                     f"{summary_result['min_display_name']}在G市盈利{summary_result['min_profit']:,}草\n")

        output_str += '\n上周期各G的收盘价为：\n'
        area_value_key_map = {
            '东': 'east_value',
            '南': 'south_value',
            '北': 'north_value',
            '珠': 'zhuhai_value',
            '深': 'shenzhen_value'
        }
        for area in ['东', '南', '北', '珠', '深']:
            end_value = summary_result['end_values'][area_value_key_map[area]]
            start_value = GMarketService.START_VALUE_MAP[area]
            output_str += GMarketService.format_g_value(end_value, start_value, area.replace('珠', '珠海').replace('深', '深圳'))

        # 生成上周期的G线图（裸 base64 经通知通道下发，bot 端组装 MessageSegment）
        last_cycle_g_value = await g_value_db.getLastCycleGValues()
        pic_data = _create_g_pic_all(_get_g_values_col_map(last_cycle_g_value))

        await notifier.notify_qq('send_group', {'groupId': main_group, 'message': output_str})
        await notifier.notify_qq('send_group', {
            'groupId': main_group,
            'message': {'imageBase64': base64.b64encode(pic_data).decode()}
        })
    else:
        await notifier.notify_qq('send_group', {
            'groupId': main_group,
            'message': "上周期暂无G市交易记录"
        })


def register(scheduler):
    """注册G市任务"""
    scheduler.add_job(
        g_change, 'cron',
        minute='*/30', misfire_grace_time=None,
        id='gmarket_g_change', name='A5 G值波动',
    )
    scheduler.add_job(
        g_reset, 'cron',
        hour='23', minute='45', misfire_grace_time=None,
        id='gmarket_g_reset', name='A6 G周期重置',
    )
    scheduler.add_job(
        g_reset_summary, 'cron',
        hour='23', minute='50', misfire_grace_time=None,
        id='gmarket_g_reset_summary', name='A6 G周期重置总结',
    )
