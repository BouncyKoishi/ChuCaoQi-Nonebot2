# -*- coding: utf-8 -*-
"""Unified asynchronous delivery for bot-rendered image cards."""

import asyncio
import threading

from nonebot.log import logger


_RENDER_LOCK = threading.Lock()


def _render_locked(renderer, render_kwargs):
    # Pillow font objects and renderer-side caches are shared process-wide.
    with _RENDER_LOCK:
        return renderer(**render_kwargs)


async def send_card(
    ctx, matcher, renderer, *, fallback_text: str, quoted: bool = True, **render_kwargs
) -> None:
    """Render a card off the event loop and deliver it, falling back to text.

    ``quoted=True`` replies to the triggering message; ``quoted=False`` sends
    the card/fallback directly via the matcher.
    """
    async def finish(message) -> None:
        if quoted:
            await ctx.finish_quoted(matcher, message)
        else:
            await matcher.finish(message)

    if not getattr(getattr(ctx, "capabilities", None), "can_send_image", True):
        await finish(fallback_text)
        return
    try:
        image_data = await asyncio.to_thread(_render_locked, renderer, render_kwargs)
        message = ctx.build_image(image_data)
    except Exception:
        logger.exception(
            "[卡片] %s 生成失败，回退为文字信息", getattr(renderer, "__name__", "renderer")
        )
        await finish(fallback_text)
        return
    await finish(message)
