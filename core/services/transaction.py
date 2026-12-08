"""service 层事务装饰器与业务异常

事务边界属于业务流程的原子性语义，统一由 service 层负责；
core.db 不含事务边界，少数需要外部事务保证原子性的函数
会在自身 docstring 注明「必须在调用方事务内执行」。
"""
import logging
from functools import wraps

from tortoise.transactions import in_transaction

logger = logging.getLogger(__name__)

INTERNAL_ERROR = 'INTERNAL'
INTERNAL_MESSAGE = '操作失败，请稍后重试'


class BizError(Exception):
    """事务内可预期的业务失败：触发回滚，并保留原错误码返回给调用方

    extra 会原样合并进返回 dict，用于兼容不同调用方使用的字段
    （例如 `errorMsg` 与 `message` 并存）。
    """

    def __init__(self, code: str, message: str = '', **extra):
        super().__init__(message or code)
        self.code = code
        self.message = message or code
        self.extra = extra


def transactional(func=None):
    """适用于返回 dict 的 service 函数

    业务失败用 ``raise BizError(code, message)`` 触发回滚；
    未预期异常记日志后返回 INTERNAL，并带 ``internal=True`` 标记，
    供 web 侧识别为 5xx 级错误。返回同时带 ``message`` 与 ``errorMsg``，
    兼容 bot 插件（读 errorMsg）与 web 前端（读 message）两种约定。
    """

    def decorator(fn):
        @wraps(fn)
        async def wrapper(*args, **kwargs):
            try:
                async with in_transaction():
                    return await fn(*args, **kwargs)
            except BizError as exc:
                logger.info('%s 业务失败: %s', fn.__qualname__, exc.code)
                payload = {'success': False, 'error': exc.code, 'message': exc.message, **exc.extra}
                payload.setdefault('errorMsg', exc.message)
                return payload
            except Exception:
                logger.exception('%s 事务执行失败', fn.__qualname__)
                return {
                    'success': False,
                    'error': INTERNAL_ERROR,
                    'message': INTERNAL_MESSAGE,
                    'errorMsg': INTERNAL_MESSAGE,
                    'internal': True,
                }

        return wrapper

    return decorator(func) if func else decorator


def transactional_bool(func=None):
    """适用于返回 bool 的 service 函数

    业务失败返回 False；未预期异常记日志后继续向上抛出，
    由调用方的外层事务统一回滚，避免错误码被误判为业务失败。
    """

    def decorator(fn):
        @wraps(fn)
        async def wrapper(*args, **kwargs):
            try:
                async with in_transaction():
                    return await fn(*args, **kwargs)
            except BizError as exc:
                logger.info('%s 业务失败: %s', fn.__qualname__, exc.code)
                return False
            except Exception:
                logger.exception('%s 事务执行失败', fn.__qualname__)
                raise

        return wrapper

    return decorator(func) if func else decorator
