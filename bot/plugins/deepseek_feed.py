"""
往鲸喂：给本项目的 DeepSeek API 账户充值的入口

流程（三条消息，全部引用源消息）：
1. !往鲸喂 [金额] → 功能说明 + 确认提示（默认 10 元）
2. 用户回 y → 调平台内部下单接口生成微信支付二维码
3. 轮询到账后写捐赠记录，并再次引用源消息提示

设计约束：
- 官机被动回复有效期 60 分钟、单聊 4 次 / 群聊 5 次，因此同一条源消息最多只回 3 条
- 平台订单无法取消，且每日下单次数有上限，所以必须「确认后才下单」+「一人一单」
- 订单状态只在内存中维护，bot 重启即丢失，已付款未记录的由管理员 SET_DONATION 补录
"""

import asyncio
import math
import time
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Dict, Optional, Tuple

from nonebot import logger
from nonebot.adapters import Bot, Event, Message
from nonebot.params import CommandArg
from nonebot.rule import Rule
from nonebot_plugin_apscheduler import scheduler

from kusa_base import send_log
from reloader import bound_db_command as on_command, db_message
from platform_context import (
    Ctx,
    build_image_message,
    build_reply_message,
    get_platform_type,
    get_platform_user_id,
)
import core.db.kusa_system as baseDB
import core.db.user as user_db
from core.services import deepseek_feed_service as pay
from core.services.admin_service import set_donation

# ==================== 常量 ====================

MIN_AMOUNT = 1
MAX_AMOUNT = 200
CONFIRM_TIMEOUT = 120
ORDER_TIMEOUT = 15 * 60
POLL_INTERVAL = 3
MAX_DAILY_ORDERS = 20

HELP_TEXT = (
    '向除草器的DeepSeek API账户充值！\n'
    '确认后生成付款码，钱会直接付给DeepSeek官方收银台。二维码15分钟内有效。\n'
    '这是纯粹的投喂，请量力而行！Chat系功能无需投喂也能使用，投喂了也不会自动解锁进阶Chat功能！\n'
    '确认到账后自动计入捐赠记录，对应的称号会自动发放。\n'
    '不要对其它人发起的二维码付款！（这会导致你的捐赠被记在别人名下）'
)

RICH_HINT = '！？富富？！\n金额太大了，不要走自动通道啦。可联系小石子'

# ==================== 内存态 ====================


@dataclass
class ConfirmSession:
    userId: int
    amount: float
    originEvent: Any
    expiresAt: float


@dataclass
class PendingOrder:
    orderId: str
    userId: int
    amount: float
    bot: Any
    originEvent: Any
    createdAt: float
    settled: bool = False


_confirms: Dict[str, ConfirmSession] = {}
_orders: Dict[str, PendingOrder] = {}
_userOrder: Dict[int, str] = {}

_order_date: str = ''
_daily_count: int = 0
_daily_exhausted: bool = False
_token_broken: bool = False
_risk_tripped: bool = False
_alerted: set = set()


def _today() -> str:
    return datetime.now().strftime('%Y-%m-%d')


def _daily_used() -> int:
    """当日已下单次数（跨天自动归零）"""
    global _order_date, _daily_count
    if _order_date != _today():
        _order_date = _today()
        _daily_count = 0
    return _daily_count


def _count_order() -> None:
    global _daily_count
    _daily_used()
    _daily_count += 1


def _event_key(event: Event) -> str:
    return f'{get_platform_type(event)}:{get_platform_user_id(event)}'


def _channel_blocked_reason() -> Optional[str]:
    """通道不可用时的统一提示"""
    if _token_broken:
        return '充值通道暂时不通（登录态失效），等待小石子处理^ ^'
    if _risk_tripped:
        return '充值通道暂时不通（账号风控），等待小石子处理^ ^'
    if _daily_exhausted:
        return '今天自助充值次数用完了，明天再来吧^ ^'
    if not pay.is_configured():
        return '充值通道还没配置好，等待小石子处理^ ^'
    return None


async def _alert(kind: str, text: str) -> None:
    """每种失败类型每个进程只提醒一次，避免刷屏"""
    if kind in _alerted:
        return
    _alerted.add(kind)
    await send_log(text)


async def _qq_of(user_id: int) -> str:
    """日志用真实 QQ 展示，取不到时退回统一用户 id"""
    try:
        qq = await user_db.getRealQQByUserId(user_id)
    except Exception:
        qq = None
    return qq or str(user_id)


# ==================== 发送 ====================


async def _send_quoted(bot: Bot, origin_event: Event, payload: Any) -> None:
    """引用源消息发送

    只能自己拼：platform_context 的 ctx.build_quoted / finish_quoted 都绑定当前事件，
    而确认后的二维码与到账提示要引用的是上一轮的指令消息，必须复用同一个事件对象
    （QQ 适配器按 event._reply_seq 递增 msg_seq，重建事件会被判重复消息丢弃）。
    """
    try:
        message = await build_reply_message(origin_event, payload)
        await bot.send(event=origin_event, message=message)
    except Exception as e:
        logger.error(f'[deepseek_feed] 消息发送失败：{e}')


def _parse_amount(text: str) -> Tuple[Optional[int], Optional[str], bool]:
    """解析金额，返回 (金额, 错误类型, 是否去掉过小数)

    错误类型：None 正常；'over' 超过上限；'invalid' 非法或低于下限
    平台只接受整数金额，带小数时自动去掉小数部分
    """
    text = (text or '').strip().split()[0] if (text or '').strip() else ''
    if not text:
        return None, 'invalid', False
    try:
        amount = float(text.replace('元', ''))
    except ValueError:
        return None, 'invalid', False
    if not math.isfinite(amount):
        return None, 'invalid', False
    if amount > MAX_AMOUNT:
        return None, 'over', False
    truncated = amount != int(amount)
    amount = int(amount)
    if amount < MIN_AMOUNT:
        return None, 'invalid', False
    return amount, None, truncated


# ==================== 指令入口 ====================

往鲸喂_cmd = on_command('往鲸喂', priority=5, block=True)


@往鲸喂_cmd.handle()
async def handle_往鲸喂(bot: Bot, ctx: Ctx, args: Message = CommandArg()):
    blocked = _channel_blocked_reason()
    if blocked:
        await _send_quoted(bot, ctx.event, blocked)
        await 往鲸喂_cmd.finish()

    user_id = await ctx.get_user_id(auto_create=True)
    if not user_id:
        await _send_quoted(bot, ctx.event, '认不出你是谁，稍后再试试吧^ ^')
        await 往鲸喂_cmd.finish()

    pending_id = _userOrder.get(user_id)
    pending = _orders.get(pending_id) if pending_id else None
    if pending:
        left = max(0, int((pending.createdAt + ORDER_TIMEOUT - time.time()) // 60))
        await _send_quoted(
            bot, ctx.event,
            f'你已有一笔 {pay.format_amount(pending.amount)} 元的未付账单（还剩约 {left} 分钟），请不要重复获取^ ^'
        )
        await 往鲸喂_cmd.finish()

    raw = args.extract_plain_text().strip()
    amount, reason, truncated = _parse_amount(raw)
    if reason == 'over':
        await _send_quoted(bot, ctx.event, RICH_HINT)
        await 往鲸喂_cmd.finish()
    if amount is None:
        await _send_quoted(
            bot, ctx.event,
            f'{HELP_TEXT}\n\n用法：!往鲸喂 金额（{MIN_AMOUNT}-{MAX_AMOUNT}元）'
        )
        await 往鲸喂_cmd.finish()

    _confirms[_event_key(ctx.event)] = ConfirmSession(
        userId=user_id,
        amount=amount,
        originEvent=ctx.event,
        expiresAt=time.time() + CONFIRM_TIMEOUT,
    )
    confirm_text = (
        f'投喂中，本次将生成 {pay.format_amount(amount)} 元充值码，钱直接付给 DeepSeek 官方收银台。确认？(y/n)'
    )
    if truncated:
        confirm_text += f'\n注：金额含小数，已自动去掉小数部分，按 {pay.format_amount(amount)} 元计算'
    await _send_quoted(bot, ctx.event, confirm_text)
    await 往鲸喂_cmd.finish()


# ==================== 二次确认 ====================

_YES = {'y', 'yes', '是', '确认'}
_NO = {'n', 'no', '否', '取消'}


def _pending_confirm(event: Event) -> Optional[ConfirmSession]:
    session = _confirms.get(_event_key(event))
    if not session:
        return None
    if time.time() > session.expiresAt:
        _confirms.pop(_event_key(event), None)
        return None
    return session


def _prune_confirms() -> None:
    """静默清理过期的确认会话（不提示用户，也不占用额度）"""
    if not _confirms:
        return
    now = time.time()
    for key in [k for k, s in _confirms.items() if now > s.expiresAt]:
        _confirms.pop(key, None)


async def _confirm_rule(event: Event) -> bool:
    session = _pending_confirm(event)
    if not session:
        return False
    text = (event.get_plaintext() or '').strip().lower()
    return text in _YES or text in _NO


确认_cmd = db_message(rule=Rule(_confirm_rule), priority=3, block=True)


@确认_cmd.handle()
async def handle_confirm(bot: Bot, ctx: Ctx):
    global _token_broken, _risk_tripped, _daily_exhausted

    key = _event_key(ctx.event)
    session = _confirms.pop(key, None)
    if not session:
        await 确认_cmd.finish()

    text = (ctx.event.get_plaintext() or '').strip().lower()
    if text in _NO:
        await _send_quoted(bot, session.originEvent, '已取消，未生成订单^ ^')
        await 确认_cmd.finish()

    blocked = _channel_blocked_reason()
    if blocked:
        await _send_quoted(bot, session.originEvent, blocked)
        await 确认_cmd.finish()

    if _daily_used() >= MAX_DAILY_ORDERS:
        await _send_quoted(
            bot, session.originEvent,
            f'今天自助充值次数达到上限了（{MAX_DAILY_ORDERS}次），明天再来吧^ ^'
        )
        await 确认_cmd.finish()

    try:
        order = await pay.create_order(session.amount)
    except pay.TokenInvalidError as e:
        _token_broken = True
        logger.error(f'[deepseek_feed] token 失效：{e}')
        await _alert('token_invalid', f'[往鲸喂] token 失效，充值通道已熔断：{e}')
        await _send_quoted(bot, session.originEvent, '充值通道暂时不通（登录态失效），等待小石子处理^ ^')
        await 确认_cmd.finish()
    except pay.DailyLimitError:
        _daily_exhausted = True
        await _alert('daily_limit', '[往鲸喂] 平台当日下单限额已耗尽，今日不再接单')
        await _send_quoted(
            bot, session.originEvent,
            '平台今日下单次数用完了，明天再来吧^ ^'
        )
        await 确认_cmd.finish()
    except pay.AccountRiskError as e:
        _risk_tripped = True
        logger.error(f'[deepseek_feed] 账号风控：{e}')
        await _alert('account_risk', '[往鲸喂] 账号被平台风控（biz_code=7），充值通道已熔断')
        await _send_quoted(bot, session.originEvent, '充值通道暂时不通（账号风控），等待小石子处理^ ^')
        await 确认_cmd.finish()
    except pay.IdentityRequiredError:
        await _alert('identity_required', '[往鲸喂] 平台账号未完成实名认证（biz_code=8）')
        await _send_quoted(bot, session.originEvent, '充值通道暂时不通（账号没实名），等待小石子处理^ ^')
        await 确认_cmd.finish()
    except pay.WhaleFeedError as e:
        logger.warning(f'[deepseek_feed] 下单失败：{e}')
        await _send_quoted(bot, session.originEvent, '充值码生成失败了，稍后再试试吧^ ^')
        await 确认_cmd.finish()

    _count_order()
    _orders[order.orderId] = PendingOrder(
        orderId=order.orderId,
        userId=session.userId,
        amount=session.amount,
        bot=bot,
        originEvent=session.originEvent,
        createdAt=time.time(),
    )
    _userOrder[session.userId] = order.orderId

    try:
        qr_png = pay.render_qr_png(order.url)
    except Exception as e:
        logger.error(f'[deepseek_feed] 二维码渲染失败：{e}')
        await _send_quoted(
            bot, session.originEvent,
            f'订单建好了但二维码画不出来，等待小石子处理^ ^（订单号 {order.orderId}）'
        )
        await 确认_cmd.finish()

    image = build_image_message(
        session.originEvent, qr_png,
        text=f'\n{pay.format_amount(session.amount)} 元 · 订单 {order.orderId}\n'
             f'保存图片后用微信扫一扫，二维码15分钟内有效'
    )
    await _send_quoted(bot, session.originEvent, image)
    await 确认_cmd.finish()


# ==================== 到账轮询 ====================


async def _settle(order: PendingOrder) -> None:
    """入账成功：写捐赠记录并提示用户（仅执行一次）"""
    if order.settled:
        return
    order.settled = True

    result: Dict[str, Any] = {'success': False, 'error': '未知错误'}
    for attempt in range(2):
        try:
            user = await baseDB.getKusaUser(order.userId)
            if not user:
                await baseDB.createKusaUser(order.userId)
            result = await set_donation(order.userId, order.amount, 'deepseek')
        except Exception as e:
            logger.error(f'[deepseek_feed] 写捐赠记录失败 userId={order.userId}：{e}')
            result = {'success': False, 'error': str(e)}
        if result.get('success'):
            break
        if attempt == 0:
            await asyncio.sleep(1)

    text: str
    qq = await _qq_of(order.userId)
    if result.get('success'):
        total = result.get('totalDonate')
        text = f'鲸鲸已到账 {pay.format_amount(order.amount)} 元，谢谢投喂！'
        if total is not None:
            text += f'\n已经记进捐赠记录啦！目前您对除草器已累计捐赠 {pay.format_amount(float(total))} 元'
        for title in result.get('autoTitles') or []:
            text += f'\n解锁称号「{title}」'
        await send_log(f'[往鲸喂] 用户{qq} 到账 {pay.format_amount(order.amount)} 元')
    else:
        logger.error(f'[deepseek_feed] 捐赠记录同步失败：{result.get("error")}')
        await _alert(
            'settle_failed',
            f'[往鲸喂] 用户{qq} 已付款 {pay.format_amount(order.amount)} 元但捐赠记录同步失败，需手动补录'
        )
        text = f'已到账 {pay.format_amount(order.amount)} 元，但捐赠记录没写进去，等待小石子补录^ ^'

    await _send_quoted(order.bot, order.originEvent, text)
    _orders.pop(order.orderId, None)
    if _userOrder.get(order.userId) == order.orderId:
        _userOrder.pop(order.userId, None)


@scheduler.scheduled_job('interval', seconds=POLL_INTERVAL, misfire_grace_time=5)
async def _poll_orders():
    """轮询未支付订单：查单本身会触发平台对账，不能省"""
    global _token_broken

    _prune_confirms()
    if not _orders or _token_broken:
        return

    now = time.time()
    for order in list(_orders.values()):
        if order.settled:
            continue
        if now - order.createdAt > ORDER_TIMEOUT:
            # 超时静默关闭，不打扰用户
            _orders.pop(order.orderId, None)
            if _userOrder.get(order.userId) == order.orderId:
                _userOrder.pop(order.userId, None)
            logger.info(f'[deepseek_feed] 订单超时关闭 {order.orderId}')
            continue

        try:
            status = await pay.query_order(order.orderId)
        except pay.TokenInvalidError as e:
            _token_broken = True
            logger.error(f'[deepseek_feed] token 失效：{e}')
            pending_ids = ', '.join(_orders.keys())
            await _alert(
                'token_invalid',
                f'[往鲸喂] token 失效，充值通道已熔断；未结算订单：{pending_ids}'
            )
            _orders.clear()
            _userOrder.clear()
            return
        except pay.WhaleFeedError as e:
            # 网络抖动不影响订单，下一轮再查
            logger.warning(f'[deepseek_feed] 查单失败 {order.orderId}：{e}')
            continue

        if status.status == 'SUCCESS' and status.walletUpdated:
            await _settle(order)
        elif status.status in pay.TERMINAL_STATUSES:
            _orders.pop(order.orderId, None)
            if _userOrder.get(order.userId) == order.orderId:
                _userOrder.pop(order.userId, None)
            logger.info(f'[deepseek_feed] 订单结束 {order.orderId} status={status.status}')
