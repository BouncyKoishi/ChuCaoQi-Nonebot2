# -*- coding: utf-8 -*-
"""Shared Pillow drawing primitives for bot-rendered image cards.

This module is deliberately independent from NoneBot commands and business
data access. Card renderers stay pure and synchronous; delivery concerns live
in ``renderers.delivery``.
"""

import unicodedata
from functools import lru_cache
from pathlib import Path
from typing import List, Tuple

from fontTools.ttLib import TTFont
from PIL import ImageDraw, ImageFont

from core.config import RESOURCE_DIR


SCALE = 2
FONT_DIR = Path(RESOURCE_DIR) / "font"
EMOJI_FONT_PATH = Path(RESOURCE_DIR) / "renderers" / "common" / "fonts" / "NotoEmoji-Variable.ttf"

_FONT_FILES = {
    "black": (r"C:\Windows\Fonts\msyhbd.ttc", r"C:\Windows\Fonts\simhei.ttf"),
    "bold": (r"C:\Windows\Fonts\msyhbd.ttc", r"C:\Windows\Fonts\simhei.ttf"),
    "medium": (r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\simsun.ttc"),
}
_PROJECT_FONT_FILES = {
    "black": "HarmonyOS_Sans_SC_Black.ttf",
    "bold": "HarmonyOS_Sans_SC_Bold.ttf",
    "medium": "HarmonyOS_Sans_SC_Medium.ttf",
}


def rgb(value: str) -> Tuple[int, int, int]:
    value = value.lstrip("#")
    return tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))


def px(value: float) -> int:
    return int(round(value * SCALE))


@lru_cache(maxsize=8)
def _font_path(weight: str) -> str:
    project_font = FONT_DIR / _PROJECT_FONT_FILES[weight]
    if project_font.is_file():
        return str(project_font)
    for candidate in _FONT_FILES[weight]:
        if Path(candidate).is_file():
            return candidate
    raise RuntimeError(f"卡片渲染缺少可用字体：{_PROJECT_FONT_FILES[weight]}")


@lru_cache(maxsize=128)
def font(weight: str, size_px: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(_font_path(weight), size_px)


@lru_cache(maxsize=96)
def _emoji_font(size_px: int) -> ImageFont.FreeTypeFont:
    emoji_font = ImageFont.truetype(str(EMOJI_FONT_PATH), size_px)
    try:
        emoji_font.set_variation_by_axes([600])
    except Exception:
        pass
    return emoji_font


@lru_cache(maxsize=12)
def _glyph_set(path: str):
    try:
        with TTFont(path, fontNumber=0, lazy=True) as font_file:
            return frozenset((font_file.getBestCmap() or {}).keys())
    except Exception:
        return None


def _supports(path: str, codepoint: int) -> bool:
    glyphs = _glyph_set(path)
    return True if glyphs is None else codepoint in glyphs


def _graphemes(text: str) -> List[str]:
    """Split into user-perceived characters, keeping common emoji joins intact."""
    clusters: List[str] = []
    index = 0
    while index < len(text):
        cluster = text[index]
        index += 1
        first = ord(cluster)
        if 0x1F1E6 <= first <= 0x1F1FF and index < len(text):
            second = ord(text[index])
            if 0x1F1E6 <= second <= 0x1F1FF:
                cluster += text[index]
                index += 1
        while index < len(text):
            current = text[index]
            codepoint = ord(current)
            is_modifier = (
                current in ("\ufe0e", "\ufe0f", "\u200d")
                or unicodedata.category(current) in ("Mn", "Mc", "Me")
                or 0x1F3FB <= codepoint <= 0x1F3FF
                or 0xE0020 <= codepoint <= 0xE007F
            )
            if not is_modifier:
                break
            cluster += current
            index += 1
            if current == "\u200d" and index < len(text):
                cluster += text[index]
                index += 1
        clusters.append(cluster)
    return clusters


def _cluster_base(cluster: str) -> int:
    for char in cluster:
        codepoint = ord(char)
        if char not in ("\ufe0e", "\ufe0f", "\u200d") and not 0x1F3FB <= codepoint <= 0x1F3FF:
            return codepoint
    return ord(cluster[0])


def _emoji_available() -> bool:
    return EMOJI_FONT_PATH.is_file()


def _emoji_size(size_px: int) -> int:
    return max(10, int(round(size_px * 0.86)))


def _uses_emoji_font(cluster: str, weight: str) -> bool:
    if not _emoji_available():
        return False
    base = _cluster_base(cluster)
    primary_path = _font_path(weight)
    emoji_path = str(EMOJI_FONT_PATH)
    primary_has = _supports(primary_path, base)
    emoji_has = _supports(emoji_path, base)
    if not emoji_has:
        return False
    if primary_has and "\ufe0f" not in cluster and "\u200d" not in cluster and base < 0x1F000:
        return False
    return not primary_has or "\ufe0f" in cluster or "\u200d" in cluster or base >= 0x1F000


@lru_cache(maxsize=512)
def text_runs(text: str, weight: str, size_px: int) -> Tuple[Tuple[str, ImageFont.FreeTypeFont], ...]:
    """Return drawable runs, falling back to Noto Emoji for unsupported glyphs."""
    primary_font = font(weight, size_px)
    primary_path = _font_path(weight)
    emoji_size = _emoji_size(size_px)
    runs: List[Tuple[str, ImageFont.FreeTypeFont]] = []
    for cluster in _graphemes(text):
        use_emoji = _uses_emoji_font(cluster, weight)
        piece = cluster
        if use_emoji:
            run_font = _emoji_font(emoji_size)
        else:
            if not _supports(primary_path, _cluster_base(cluster)):
                for replacement in ("◆", "★", "•", "?"):
                    if _supports(primary_path, ord(replacement)):
                        piece = replacement
                        break
            run_font = primary_font
        if runs and runs[-1][1] is run_font:
            runs[-1] = (runs[-1][0] + piece, run_font)
        else:
            runs.append((piece, run_font))
    return tuple(runs)


def measure_text(draw: ImageDraw.ImageDraw, text: str, weight: str, size_px: int) -> float:
    return sum(draw.textlength(piece, font=run_font) for piece, run_font in text_runs(text, weight, size_px))


def draw_rich_text(
    draw: ImageDraw.ImageDraw,
    xy: Tuple[int, int],
    text: str,
    weight: str,
    size_px: int,
    fill: Tuple[int, int, int],
    anchor: str = "la",
) -> None:
    """Draw one line with Pillow-compatible anchors while mixing font runs."""
    x, y = xy
    width = measure_text(draw, text, weight, size_px)
    horizontal = anchor[0]
    vertical = anchor[1] if len(anchor) > 1 else "a"
    if horizontal == "m":
        x -= width / 2
    elif horizontal == "r":
        x -= width
    ascent, descent = font(weight, size_px).getmetrics()
    if vertical == "a":
        baseline = y + ascent
    elif vertical == "s":
        baseline = y
    elif vertical == "m":
        baseline = y + (ascent - descent) / 2
    elif vertical == "d":
        baseline = y - descent
    else:
        baseline = y
    emoji_font = _emoji_font(_emoji_size(size_px)) if _emoji_available() else None
    for piece, run_font in text_runs(text, weight, size_px):
        optical_baseline = baseline - size_px * 0.05 if run_font is emoji_font else baseline
        draw.text((x, optical_baseline), piece, font=run_font, fill=fill, anchor="ls")
        x += draw.textlength(piece, font=run_font)


def fit_rich_text(
    draw: ImageDraw.ImageDraw,
    text: str,
    weight: str,
    start_size: int,
    min_size: int,
    max_width_px: int,
) -> Tuple[str, int]:
    for size in range(start_size, min_size - 1, -1):
        size_px = px(size)
        if measure_text(draw, text, weight, size_px) <= max_width_px:
            return text, size_px
    size_px = px(min_size)
    shortened = text
    while shortened and measure_text(draw, shortened + "…", weight, size_px) > max_width_px:
        shortened = shortened[:-1]
    return ((shortened + "…") if shortened else "…"), size_px


def fit_text(
    draw: ImageDraw.ImageDraw,
    text: str,
    weight: str,
    start_size: int,
    min_size: int,
    max_width_px: int,
) -> Tuple[str, ImageFont.FreeTypeFont]:
    """Fit a single numeric/static line by shrinking the type first."""
    for size in range(start_size, min_size - 1, -1):
        sized_font = font(weight, px(size))
        if draw.textlength(text, font=sized_font) <= max_width_px:
            return text, sized_font
    sized_font = font(weight, px(min_size))
    shortened = text
    while shortened and draw.textlength(shortened + "…", font=sized_font) > max_width_px:
        shortened = shortened[:-1]
    return ((shortened + "…") if shortened else "…"), sized_font
