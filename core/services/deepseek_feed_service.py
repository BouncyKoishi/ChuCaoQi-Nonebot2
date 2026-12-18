"""
往鲸喂：DeepSeek 开放平台充值服务

只做充值链路的最小集合：下单、查单、二维码渲染。
鉴权使用 DSH 账号 token（请求头 x-dsh-auth-token），该 token 无过期机制，
只有显式登出或服务端吊销才会失效（表现为 HTTP 401 或 code=40003）。

调用方：bot/plugins/deepseek_feed.py
"""

import io
import uuid
from dataclasses import dataclass
from typing import Any, Dict, Optional
from urllib.parse import quote

import httpx
import qrcode

from core.config import plugin_config

PLATFORM_ORIGIN = 'https://platform.deepseek.com'
TOKEN_CONFIG_KEY = 'dshToken'

# 订单终态：命中任一即停止轮询
TERMINAL_STATUSES = frozenset({
    'SUCCESS', 'FAILED', 'CLOSED', 'CANCELLED', 'CANCELED',
    'EXPIRED', 'REFUND', 'REFUNDED',
})


class WhaleFeedError(Exception):
    """充值链路错误基类"""

    # 同一次下单稍后可重试（网络抖动、平台 5xx 等）
    retryable = False


class TokenInvalidError(WhaleFeedError):
    """token 缺失或被吊销（40003 / 401），需要人工重新登录取 token"""


class DailyLimitError(WhaleFeedError):
    """超出平台当日下单次数限额（biz_code=6）"""


class AccountRiskError(WhaleFeedError):
    """账号风控（biz_code=7），需要立即熔断"""


class IdentityRequiredError(WhaleFeedError):
    """账号未实名（biz_code=8）"""


class PlatformError(WhaleFeedError):
    """网络异常、响应不可解析或其它业务错误"""

    retryable = True


@dataclass
class PaymentOrder:
    orderId: str
    url: str
    amount: float


@dataclass
class OrderStatus:
    orderId: str
    status: str
    paidAt: Optional[str]
    walletUpdated: bool


def get_token() -> str:
    """读取配置里的 DSH 账号 token"""
    token = plugin_config.get(TOKEN_CONFIG_KEY)
    return token.strip() if isinstance(token, str) else ''


def is_configured() -> bool:
    return bool(get_token())


def format_amount(amount: float) -> str:
    """金额转平台要求的字符串（最多两位小数，去掉多余的 0）"""
    text = f'{amount:.2f}'.rstrip('0').rstrip('.')
    return text or '0'


def _build_headers(token: str, with_body: bool) -> Dict[str, str]:
    """请求头：origin / referer 用于通过平台前置校验，不能省"""
    headers = {
        'accept': 'application/json',
        'user-agent': 'chucaoqi-deepseek-feed/1.0',
        'origin': PLATFORM_ORIGIN,
        'referer': f'{PLATFORM_ORIGIN}/top_up',
        'x-dsh-auth-token': token,
    }
    if with_body:
        headers['content-type'] = 'application/json'
    return headers


def _raise_for_biz_code(biz_code: int, biz_msg: str) -> None:
    if biz_code == 0:
        return
    if biz_code == 1:
        raise PlatformError('金额不合法')
    if biz_code == 2:
        raise PlatformError('币种不支持')
    if biz_code == 4:
        raise PlatformError('支付方式不支持')
    if biz_code == 6:
        raise DailyLimitError('超出平台当日下单限额')
    if biz_code == 7:
        raise AccountRiskError('账号被平台风控')
    if biz_code == 8:
        raise IdentityRequiredError('账号需要完成实名认证')
    raise PlatformError(f'平台业务错误 biz_code={biz_code} {biz_msg}'.strip())


async def _call(method: str, path: str, body: Optional[dict] = None,
                timeout: float = 10.0) -> Dict[str, Any]:
    """调用平台接口并解包三层响应外壳 {code, msg, data: {biz_code, biz_msg, biz_data}}"""
    token = get_token()
    if not token:
        raise TokenInvalidError('未配置 dshToken')

    headers = _build_headers(token, body is not None)
    kwargs: Dict[str, Any] = {'headers': headers}
    if body is not None:
        kwargs['json'] = body

    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.request(method, PLATFORM_ORIGIN + path, **kwargs)
    except httpx.HTTPError as e:
        raise PlatformError(f'网络请求失败：{e}')

    try:
        payload = response.json()
    except ValueError:
        raise PlatformError(f'响应不是 JSON（HTTP {response.status_code}）')
    if not isinstance(payload, dict):
        raise PlatformError('响应结构异常')

    code = payload.get('code') or 0
    if code != 0:
        if code == 40003:
            raise TokenInvalidError('登录态失效（40003），需要重新获取 token')
        raise PlatformError(f'接口错误 code={code} {payload.get("msg") or ""}'.strip())

    data = payload.get('data')
    if not isinstance(data, dict):
        data = {}
    _raise_for_biz_code(int(data.get('biz_code') or 0), str(data.get('biz_msg') or ''))

    biz_data = data.get('biz_data')
    return biz_data if isinstance(biz_data, dict) else {}


async def create_order(amount: float, timeout: float = 10.0) -> PaymentOrder:
    """微信支付下单，返回订单号与二维码内容（weixin:// 短链）"""
    body = {
        'order_info': {
            'payment_method_type': 'WECHAT',
            'amount': format_amount(amount),
            'currency': 'CNY',
            'request_id': str(uuid.uuid4()),
        },
        'terminal_type': 'WEB',
    }
    data = await _call('POST', '/api/v1/payments', body=body, timeout=timeout)

    order_id = data.get('payment_order_id')
    url = data.get('url')
    if not order_id or not url:
        raise PlatformError('下单响应缺少订单号或支付链接')
    return PaymentOrder(orderId=str(order_id), url=str(url), amount=amount)


async def query_order(orderId: str, timeout: float = 10.0) -> OrderStatus:
    """查单：同时触发平台对账，未支付返回 CREATED"""
    data = await _call('POST', f'/api/v1/payments/{quote(orderId)}/capture', timeout=timeout)
    order = data.get('order')
    if not isinstance(order, dict):
        order = data
    return OrderStatus(
        orderId=orderId,
        status=str(order.get('status') or 'UNKNOWN'),
        paidAt=order.get('paid_at'),
        walletUpdated=bool(order.get('wallet_updated')),
    )


def render_qr_png(url: str) -> bytes:
    """把支付链接渲染成 PNG 二维码（M 级纠错、4 模块静区）"""
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=10,
        border=4,
    )
    qr.add_data(url)
    qr.make(fit=True)
    image = qr.make_image(fill_color='black', back_color='white')
    buffer = io.BytesIO()
    image.save(buffer, format='PNG')
    return buffer.getvalue()
