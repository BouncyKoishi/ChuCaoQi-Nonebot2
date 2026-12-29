# -*- coding: utf-8 -*-
"""Warehouse text cards for ``!仓库`` (brief) and ``!仓库详情`` (detail).

This is the reference card module for future command replies: one command owns
one module. Cross-command infrastructure lives only in ``renderers.kit`` and
``renderers.delivery``; metadata, formatting, themes and both layouts stay here.
"""

import io
import math
from dataclasses import dataclass
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, NamedTuple, Optional, Tuple

import pytz
import yaml
from PIL import Image, ImageDraw, ImageFont

from core.config import RESOURCE_DIR
from renderers.kit import (
    draw_rich_text as _draw_rich_text,
    fit_rich_text as _fit_rich_text,
    fit_text as _fit_text,
    font as _font,
    has_visible_text as _has_visible_text,
    measure_text as _measure_text,
    px as _px,
    rgb,
)


Color = Tuple[int, int, int]


# ============================================================================
# Shared warehouse presentation data, icons and text formatting
# ============================================================================

ICON_DIR = Path(RESOURCE_DIR) / "renderers" / "warehouse" / "icons"
META_PATH = Path(RESOURCE_DIR) / "renderers" / "warehouse" / "inventory_meta.yaml"

with META_PATH.open("r", encoding="utf-8") as _meta_file:
    INVENTORY_META = yaml.safe_load(_meta_file)

ITEM_STYLES = {
    name: (style[0], style[1]) for name, style in INVENTORY_META["item_styles"].items()
}
FALLBACK_STYLES = {
    name: (style[0], style[1]) for name, style in INVENTORY_META["fallback_styles"].items()
}
FACILITY_ORDER = tuple(INVENTORY_META["facility_order"])
FACILITY_NAMES = frozenset(FACILITY_ORDER)
PRODUCTION_ORDER = tuple(INVENTORY_META.get("production_order") or ())
PROP_ORDER = tuple(INVENTORY_META.get("prop_order") or ())
BRIEF_ITEMS = tuple(INVENTORY_META.get("brief_items") or ())
AUTOMATION_CORE_NAME = INVENTORY_META["core_item"]


class InventoryGroups(NamedTuple):
    """Display-ready inventory separated into the groups understood by the cards."""

    production: List[Dict[str, Any]]
    facilities: List[Dict[str, Any]]
    g_items: List[Dict[str, Any]]
    props: List[Dict[str, Any]]
    core_amount: int


@lru_cache(maxsize=192)
def _tinted_icon(glyph: str, color: Tuple[int, int, int], size_px: int) -> Image.Image:
    """Recolor a Lucide alpha-mask PNG; missing glyphs fall back to the package icon."""
    path = ICON_DIR / f"{glyph}.png"
    if not path.is_file():
        path = ICON_DIR / "package.png"
    with Image.open(path) as source:
        alpha = source.convert("RGBA").getchannel("A").resize(
            (size_px, size_px), Image.Resampling.LANCZOS
        )
    image = Image.new("RGBA", (size_px, size_px), color + (0,))
    image.putalpha(alpha)
    return image


def _item_style(item: Dict[str, Any]) -> Tuple[str, str]:
    """Resolve (icon glyph, tone name) from YAML, with category fallbacks."""
    name = str(item.get("name") or "")
    if name in ITEM_STYLES:
        return ITEM_STYLES[name]
    if item.get("type") == "财产":
        return FALLBACK_STYLES["财产"]
    return FALLBACK_STYLES["default"]


def _g_row_name(name: str) -> str:
    """Strip the storage prefix from G holdings such as ``G(北校区)``."""
    if name.startswith("G(") and name.endswith(")"):
        return name[2:-1]
    return name


def _sort_by_order(
    entries: List[Dict[str, Any]], order: Tuple[str, ...]
) -> List[Dict[str, Any]]:
    """Sort by YAML order; unlisted new items stay in DB order after known items."""
    rank = {name: index for index, name in enumerate(order)}
    return sorted(
        entries,
        key=lambda entry: rank.get(str((entry.get("item") or {}).get("name") or ""), len(rank)),
    )


def _split_inventory(raw_items: List[Dict[str, Any]]) -> InventoryGroups:
    """Group raw warehouse rows and extract the automation-core balance."""
    production: List[Dict[str, Any]] = []
    facilities: List[Dict[str, Any]] = []
    g_items: List[Dict[str, Any]] = []
    props: List[Dict[str, Any]] = []
    core_amount = 0
    for entry in raw_items:
        amount = int(entry.get("amount") or 0)
        if amount == 0:
            continue
        item = entry.get("item") or {}
        name = str(item.get("name") or "")
        item_type = item.get("type")
        if item_type == "财产":
            if name in FACILITY_NAMES:
                facilities.append(entry)
            else:
                production.append(entry)
        elif item_type == "G":
            g_items.append(entry)
        elif item_type == "道具":
            if name == AUTOMATION_CORE_NAME:
                core_amount = amount
            else:
                props.append(entry)
    return InventoryGroups(
        production=_sort_by_order(production, PRODUCTION_ORDER),
        facilities=_sort_by_order(facilities, FACILITY_ORDER),
        g_items=g_items,
        props=_sort_by_order(props, PROP_ORDER),
        core_amount=core_amount,
    )


def _should_show_amount(section_kind: str, item: Dict[str, Any]) -> bool:
    """Cap-1 facilities are ownership flags, so their count is omitted."""
    return not (section_kind == "facility" and item.get("amountLimit") == 1)


def _is_disabled_controllable(entry: Dict[str, Any]) -> bool:
    """Whether an owned controllable item is currently switched off."""
    item = entry.get("item") or {}
    return bool(item.get("isControllable")) and not bool(entry.get("allowUse", True))

def warehouse_display_name(
    name: Optional[str], qq: Any = None, user_id: Any = None
) -> str:
    """Name if present, else bare QQ, else ``UIDX`` with no space or placeholder."""
    cleaned = str(name).strip() if name is not None else ""
    if cleaned and _has_visible_text(cleaned):
        return cleaned
    qq_text = str(qq).strip() if qq is not None else ""
    if qq_text:
        return qq_text
    return f"UID{user_id}"


def _warehouse_name_from_contact(contact_text: str) -> str:
    """Recover the header fallback from the contact line for direct renderer callers."""
    text = (contact_text or "").strip()
    if text.startswith("QQ "):
        return text[3:].strip()
    if text.startswith("UID "):
        return f"UID{text[4:].strip()}"
    return text


def _format_item_amount(amount: int) -> str:
    """Compact large item counts as k/m/b with one decimal; keep small counts exact."""
    sign = "-" if amount < 0 else ""
    magnitude = abs(amount)
    units = ((1_000_000_000, "b"), (1_000_000, "m"), (1_000, "k"))
    for index, (unit, suffix) in enumerate(units):
        if magnitude < unit:
            continue
        value = magnitude / unit
        # 999,950 must not render as "1000.0k"; promote it to "1.0m".
        if round(value, 1) >= 1000 and index > 0:
            larger_unit, larger_suffix = units[index - 1]
            value, suffix = magnitude / larger_unit, larger_suffix
        return f"{sign}{value:.1f}{suffix}"
    return f"{amount:,}"


def _format_daily_value(amount: int) -> str:
    """Signed daily estimate; keep exact integers for everyday magnitudes."""
    if amount == 0:
        return "0"
    sign = "+" if amount > 0 else "-"
    magnitude = abs(amount)
    if magnitude >= 1_000_000_000_000:
        return f"{sign}{magnitude / 1_000_000_000_000:.2f}万亿"
    if magnitude >= 100_000_000:
        return f"{sign}{magnitude / 100_000_000:.2f}亿"
    return f"{amount:+,}"


def _format_exact_amount(amount: int) -> str:
    """Exact comma-grouped integer for G holdings (never k/m/b shortened)."""
    return f"{int(amount):,}"


def _timestamp_now() -> str:
    """Card footer timestamp in the project's Asia/Shanghai timezone."""
    return datetime.now(pytz.timezone("Asia/Shanghai")).strftime("%Y-%m-%d %H:%M")


# ============================================================================
# Shared small drawing components
# ============================================================================

def _draw_pill(
    draw: ImageDraw.ImageDraw,
    *,
    right_px: int,
    center_y_px: int,
    text: str,
    font: ImageFont.FreeTypeFont,
    fill: Tuple[int, int, int],
    text_fill: Tuple[int, int, int],
    pad_x: int,
    height_px: int,
) -> int:
    """Draw a right-aligned rounded badge and return its left edge."""
    text_w = int(round(draw.textlength(text, font=font)))
    width = text_w + pad_x * 2
    left_px = right_px - width
    draw.rounded_rectangle(
        (left_px, center_y_px - height_px // 2, right_px, center_y_px + height_px // 2),
        radius=height_px // 2,
        fill=fill,
    )
    draw.text(
        (right_px - pad_x, center_y_px), text, font=font, fill=text_fill, anchor="rm"
    )
    return left_px


def _draw_top_badge_core(
    canvas: Image.Image,
    draw: ImageDraw.ImageDraw,
    *,
    metrics: Any,
    right_px: int,
    top_px: int,
    text: str,
    glyph: str,
    icon_color: Tuple[int, int, int],
    text_color: Tuple[int, int, int],
    fill: Tuple[int, int, int],
    outline: Tuple[int, int, int],
) -> int:
    """Draw a right-aligned donor/scout badge and return its left edge."""
    text_font = _font("bold", _px(metrics.badge_font_size))
    text_w = int(round(draw.textlength(text, font=text_font)))
    icon_px = _px(metrics.badge_icon_size)
    gap = _px(metrics.badge_icon_gap)
    pad_left = _px(metrics.badge_pad_left)
    pad_right = _px(metrics.badge_pad_right)
    height = _px(metrics.badge_height)
    total = pad_left + icon_px + gap + text_w + pad_right
    left = right_px - total
    draw.rounded_rectangle(
        (left, top_px, left + total, top_px + height),
        radius=height // 2,
        fill=fill,
        outline=outline,
        width=_px(metrics.badge_border_width),
    )
    canvas.alpha_composite(
        _tinted_icon(glyph, icon_color, icon_px),
        (left + pad_left, top_px + (height - icon_px) // 2),
    )
    draw.text(
        (left + pad_left + icon_px + gap, top_px + height // 2),
        text,
        font=text_font,
        fill=text_color,
        anchor="lm",
    )
    return left

# ============================================================================
# Themes: brief `!仓库` and long `!仓库详情`
# ============================================================================

BRIEF_WIDTH = 1080
BRIEF_CONTENT_PADDING_X = 36
BRIEF_CONTENT_LEFT = BRIEF_CONTENT_PADDING_X
BRIEF_CONTENT_WIDTH = BRIEF_WIDTH - BRIEF_CONTENT_LEFT * 2
BRIEF_CONTENT_RIGHT = BRIEF_CONTENT_LEFT + BRIEF_CONTENT_WIDTH

# Configured shortlist is laid out as a two-column grid.
BRIEF_GRID_COLUMNS = 2
BRIEF_TILE_GAP_X = 16
BRIEF_TILE_WIDTH = (BRIEF_CONTENT_WIDTH - BRIEF_TILE_GAP_X * (BRIEF_GRID_COLUMNS - 1)) // BRIEF_GRID_COLUMNS

@dataclass(frozen=True)
class BriefPalette:
    card_bg: Color
    card_line: Color
    ink: Color
    muted: Color
    row_bg: Color
    row_border: Color
    amount_prefix: Color
    danger: Color
    danger_bg: Color
    zero_value: Color
    summary_bg: Color
    summary_border: Color
    summary_divider: Color
    daily_kusa_bg: Color
    daily_kusa_text: Color
    vip_fill: Color
    vip_border: Color
    vip_text: Color
    title_chip_fill: Color
    title_chip_text: Color
    scout_text: Color
    scout_bg: Color
    scout_border: Color
    donor_icon: Color
    donor_text: Color
    donor_bg: Color
    donor_border: Color
    disabled_row_bg: Color
    disabled_row_border: Color
    disabled_chip_bg: Color
    disabled_icon: Color
    disabled_text: Color
    disabled_prefix: Color
    disabled_tag_bg: Color
    disabled_tag_text: Color


BRIEF_P = BriefPalette(
    card_bg=rgb("#FFFFFF"),
    card_line=rgb("#E8EEE9"),
    ink=rgb("#162B26"),
    muted=rgb("#6D8179"),
    row_bg=rgb("#F7FAF8"),
    row_border=rgb("#E8EFEA"),
    amount_prefix=rgb("#7F9289"),
    danger=rgb("#B25A43"),
    danger_bg=rgb("#FBEAE5"),
    zero_value=rgb("#73897E"),
    summary_bg=rgb("#F6FAF8"),
    summary_border=rgb("#DDE9E2"),
    summary_divider=rgb("#DFE9E3"),
    daily_kusa_bg=rgb("#DDF1E6"),
    daily_kusa_text=rgb("#247B5C"),
    vip_fill=rgb("#FCF5E7"),
    vip_border=rgb("#EFDDBE"),
    vip_text=rgb("#916B25"),
    title_chip_fill=rgb("#E8F4ED"),
    title_chip_text=rgb("#26775E"),
    scout_text=rgb("#1D5865"),
    scout_bg=rgb("#E6F2F5"),
    scout_border=rgb("#C9DEE5"),
    donor_icon=rgb("#AA7927"),
    donor_text=rgb("#946522"),
    donor_bg=rgb("#FFF8EA"),
    donor_border=rgb("#F0DBB4"),
    disabled_row_bg=rgb("#FBF8F2"),
    disabled_row_border=rgb("#E7D8C2"),
    disabled_chip_bg=rgb("#ECE9E1"),
    disabled_icon=rgb("#93A097"),
    disabled_text=rgb("#76847D"),
    disabled_prefix=rgb("#A7B0A9"),
    disabled_tag_bg=rgb("#F8EBD9"),
    disabled_tag_text=rgb("#9A6823"),
)

TONES: Dict[str, Dict[str, Color]] = {
    "green": {"fg": rgb("#2C946B"), "bg": rgb("#E7F4EC")},
    "teal": {"fg": rgb("#178991"), "bg": rgb("#E4F3F2")},
    "blue": {"fg": rgb("#4677CC"), "bg": rgb("#EAF1FC")},
    "violet": {"fg": rgb("#7561D0"), "bg": rgb("#F0ECFA")},
    "orange": {"fg": rgb("#D28635"), "bg": rgb("#FBF0E2")},
    "rose": {"fg": rgb("#D05B78"), "bg": rgb("#FBEBEF")},
    "amber": {"fg": rgb("#AD8A25"), "bg": rgb("#FAF2DA")},
    "slate": {"fg": rgb("#587B7A"), "bg": rgb("#EAF2F1")},
}


@dataclass(frozen=True)
class BriefHeaderMetrics:
    # Main identity row / subtitle row.
    name_center_y: int = 82
    subtitle_center_y: int = 158
    name_font_size: int = 56
    name_min_size: int = 20
    name_max_width: int = 760
    vip_font_size: int = 30
    vip_pad_x: int = 16
    vip_height: int = 52
    vip_radius: int = 14
    vip_text_nudge: int = 1
    vip_gap: int = 16
    vip_border_width: float = 1.3
    title_font_size: int = 31
    title_min_size: int = 18
    title_chip_pad_x: int = 16
    title_chip_height: int = 49
    title_chip_radius: int = 14
    title_contact_gap: int = 18
    contact_font_size: int = 29
    title_reserve_slop: int = 4
    # Top-right donor / scout badge.
    badge_center_y: int = 76
    badge_font_size: int = 27
    badge_icon_size: int = 24
    badge_icon_gap: int = 9
    badge_pad_left: int = 18
    badge_pad_right: int = 20
    badge_height: int = 52
    badge_border_width: float = 1.8
    badge_name_gap: int = 18


@dataclass(frozen=True)
class BriefSummaryMetrics:
    top: int = 211
    height: int = 344
    radius: int = 30
    padding_x: int = 32
    border_width: float = 1.4
    label_font_size: int = 34
    # All values below are relative to the panel top (so the rhythm moves together).
    label_y: int = 36
    daily_font_size: int = 29
    daily_pad_x: int = 14
    daily_height: int = 44
    main_font_size: int = 82
    main_min_size: int = 34
    main_top: int = 72
    divider_y: int = 192
    divider_width: float = 1.4
    lower_gap: int = 48
    lower_label_font_size: int = 34
    lower_label_y: int = 226
    lower_value_font_size: int = 58
    lower_value_min_size: int = 24
    lower_value_y: int = 259
    lower_daily_height: int = 42


@dataclass(frozen=True)
class BriefSectionMetrics:
    heading_y: int = 606
    heading_font_size: int = 40
    heading_to_rows: int = 42
    row_height: int = 112
    row_gap: int = 16


@dataclass(frozen=True)
class BriefRowMetrics:
    radius: int = 22
    border_width: float = 1.2
    padding_left: int = 18
    padding_right: int = 18
    icon_size: int = 58
    icon_radius: int = 18
    glyph_size: int = 36
    icon_text_gap: int = 16
    name_font_size: int = 38
    name_min_size_no_amount: int = 28
    # Long configured names may shrink when paired with a compact large amount.
    name_min_size_with_amount: int = 28
    value_font_size: int = 36
    prefix_font_size: int = 27
    prefix_gap: int = 3
    name_gap: int = 9
    disabled_tag_font_size: int = 18
    disabled_tag_pad_x: int = 8
    disabled_tag_height: int = 26
    disabled_tag_radius: int = 8
    disabled_tag_gap: int = 7


@dataclass(frozen=True)
class BriefCardMetrics:
    footer_line_width: float = 1.3
    footer_font_size: int = 21
    footer_gap: int = 24
    footer_line_to_text: int = 26
    footer_hint_font_size: int = 22
    footer_hint_gap: int = 32
    footer_hint_to_bottom: int = 36


BRIEF_HEADER = BriefHeaderMetrics()
BRIEF_SUMMARY = BriefSummaryMetrics()
BRIEF_SECTION = BriefSectionMetrics()
BRIEF_ROW = BriefRowMetrics()
BRIEF_CARD = BriefCardMetrics()

# ============================================================================
# Detail theme
# ============================================================================

DETAIL_WIDTH = 880
DETAIL_CONTENT_PADDING_X = 36
DETAIL_CONTENT_LEFT = DETAIL_CONTENT_PADDING_X
DETAIL_CONTENT_WIDTH = DETAIL_WIDTH - DETAIL_CONTENT_LEFT * 2
DETAIL_CONTENT_RIGHT = DETAIL_CONTENT_LEFT + DETAIL_CONTENT_WIDTH

DETAIL_HEADER_TOP = 44
DETAIL_HEADER_DIVIDER_Y = 160
DETAIL_SUMMARY_TOP = 190
DETAIL_SUMMARY_HEIGHT = 258

DETAIL_SECTION_GAP = 36
DETAIL_SECTION_HEADER_HEIGHT = 60
DETAIL_TILE_GAP_X = 16
DETAIL_TILE_WIDTH = (DETAIL_CONTENT_WIDTH - DETAIL_TILE_GAP_X) // 2
DETAIL_TILE_HEIGHT = 72
DETAIL_TILE_GAP_Y = 12
DETAIL_G_ROW_HEIGHT = DETAIL_TILE_HEIGHT
DETAIL_G_ROW_GAP = DETAIL_TILE_GAP_Y
DETAIL_EMPTY_HEIGHT = 236

# Palette
DETAIL_CARD_BG = rgb("#FFFFFF")
DETAIL_CARD_LINE = rgb("#E8EEE9")
DETAIL_INK = rgb("#162B26")
DETAIL_MUTED = rgb("#6D8179")
DETAIL_ROW_BG = rgb("#F7FAF8")
DETAIL_ROW_BORDER = rgb("#E8EFEA")
DETAIL_AMOUNT_PREFIX = rgb("#7F9289")

DETAIL_DANGER = rgb("#B25A43")
DETAIL_DANGER_BG = rgb("#FBEAE5")
DETAIL_ZERO_VALUE = rgb("#73897E")
DETAIL_SUMMARY_BG = rgb("#F6FAF8")
DETAIL_SUMMARY_BORDER = rgb("#DDE9E2")
DETAIL_SUMMARY_DIVIDER = rgb("#DFE9E3")
DETAIL_DAILY_KUSA_BG = rgb("#DDF1E6")
DETAIL_DAILY_KUSA_TEXT = rgb("#247B5C")

DETAIL_VIP_FILL = rgb("#FCF5E7")
DETAIL_VIP_BORDER = rgb("#EFDDBE")
DETAIL_VIP_TEXT = rgb("#916B25")
DETAIL_TITLE_CHIP_FILL = rgb("#E8F4ED")
DETAIL_TITLE_CHIP_TEXT = rgb("#26775E")
DETAIL_SCOUT_CHIP_FILL = rgb("#DCEFF3")
DETAIL_SCOUT_CHIP_TEXT = rgb("#235F6C")
DETAIL_SCOUT_TEXT = rgb("#1D5865")
DETAIL_SCOUT_BG = rgb("#E6F2F5")
DETAIL_SCOUT_BORDER = rgb("#C9DEE5")
DETAIL_DONOR_ICON = rgb("#AA7927")
DETAIL_DONOR_TEXT = rgb("#946522")
DETAIL_DONOR_BG = rgb("#FFF8EA")
DETAIL_DONOR_BORDER = rgb("#F0DBB4")
DETAIL_SUBTITLE_DOT = rgb("#9BADA5")

DETAIL_DISABLED_ROW_BG = rgb("#FBF8F2")
DETAIL_DISABLED_ROW_BORDER = rgb("#E7D8C2")
DETAIL_DISABLED_CHIP_BG = rgb("#ECE9E1")
DETAIL_DISABLED_ICON = rgb("#93A097")
DETAIL_DISABLED_TEXT = rgb("#76847D")
DETAIL_DISABLED_PREFIX = rgb("#A7B0A9")
DETAIL_DISABLED_TAG_BG = rgb("#F8EBD9")
DETAIL_DISABLED_TAG_TEXT = rgb("#9A6823")
DETAIL_G_BG = rgb("#EDF5FD")
DETAIL_G_BORDER = rgb("#D8E7F8")
DETAIL_G_TEXT = rgb("#1F3A59")
DETAIL_G_ACCENT = rgb("#2D67C0")
DETAIL_G_BADGE_BG = rgb("#3D7DE0")
DETAIL_G_PREFIX = rgb("#6F8EB9")
DETAIL_WHITE = rgb("#FFFFFF")

DETAIL_EMPTY_HALO_OUTER = rgb("#F0F8F3")
DETAIL_EMPTY_HALO_INNER = rgb("#E2F2E9")
DETAIL_EMPTY_HALO_BORDER = rgb("#D3E8DC")


@dataclass(frozen=True)
class DetailHeaderMetrics:
    name_center_offset: int = 17
    vip_font_size: int = 22
    vip_pad_x: int = 12
    vip_height: int = 36
    vip_radius: int = 11
    vip_text_nudge: int = 1
    vip_gap: int = 12
    badge_font_size: int = 20
    badge_icon_size: int = 18
    badge_icon_gap: int = 7
    badge_pad_left: int = 14
    badge_pad_right: int = 15
    badge_height: int = 38
    badge_top_nudge: int = 1
    badge_name_gap: int = 14
    name_font_size: int = 38
    name_min_size: int = 27
    name_min_width: int = 100
    subtitle_offset: int = 68
    contact_font_size: int = 21
    contact_dot_radius: float = 1.8
    contact_gap_after_chip: int = 10
    contact_gap_after_dot: int = 10
    title_min_width: int = 64
    title_reserve_slop: int = 2
    title_font_size: int = 20
    title_min_size: int = 17
    title_chip_pad_x: int = 11
    title_chip_height: int = 32
    title_chip_radius: int = 10
    divider_width: float = 1.3
    badge_border_width: float = 1.3


@dataclass(frozen=True)
class DetailSummaryMetrics:
    radius: int = 24
    padding_x: int = 24
    label_font_size: int = 23
    label_center_y: int = 37
    daily_font_size: int = 18
    daily_pad_x: int = 10
    daily_height: int = 28
    main_font_size: int = 48
    main_min_size: int = 16
    main_anchor_y: int = 63
    divider_y: int = 146
    columns_line_top: int = 164
    columns_line_bottom: int = 241
    column_gap: int = 24
    stat_label_font_size: int = 21
    stat_label_y: int = 172
    stat_value_font_size: int = 36
    stat_value_min_size: int = 14
    stat_value_y: int = 196
    border_width: float = 1.4
    divider_width: float = 1.2


@dataclass(frozen=True)
class DetailSectionMetrics:
    header_center_offset: int = 23
    title_font_size: int = 30


@dataclass(frozen=True)
class DetailRowMetrics:
    radius: int = 18
    border_width: float = 1.3
    padding_left: int = 12
    padding_right: int = 16
    icon_size: int = 40
    icon_radius: int = 13
    glyph_size: int = 24
    icon_text_gap: int = 11
    tag_font_size: int = 16
    tag_pad_x: int = 7
    tag_gap: int = 7
    tag_height: int = 24
    tag_radius: int = 7
    tag_text_nudge: int = 1
    name_font_size: int = 32
    name_min_size_no_amount: int = 15
    name_min_size_with_amount: int = 11
    amount_font_size: int = 27
    amount_min_size: int = 8
    prefix_min_size: int = 12
    prefix_size_delta: int = 5
    name_gap: int = 8
    amount_gap: int = 5
    fallback_amount_min_size: int = 12
    fallback_amount_max_width: int = 190
    fallback_prefix_font_size: int = 22
    fallback_name_min_width: int = 48
    fallback_name_min_size: int = 15
    g_amount_min_size: int = 12
    g_amount_max_width: int = 300
    g_name_min_size: int = 18
    g_name_min_width: int = 60
    badge_font_size: int = 23
    badge_text_nudge: int = 1


@dataclass(frozen=True)
class DetailEmptyMetrics:
    halo_offset_y: int = 72
    outer_radius: int = 66
    inner_radius: int = 53
    glyph_size: int = 64
    title_offset_y: int = 165
    title_font_size: int = 29
    subtitle_offset_y: int = 204
    subtitle_font_size: int = 20
    halo_border_width: float = 1.2


@dataclass(frozen=True)
class DetailCardMetrics:
    footer_line_width: float = 1.3
    footer_font_size: int = 20
    footer_gap: int = 24
    footer_line_to_text: int = 26
    footer_text_to_bottom: int = 50


DETAIL_HEADER = DetailHeaderMetrics()
DETAIL_SUMMARY = DetailSummaryMetrics()
DETAIL_SECTION = DetailSectionMetrics()
DETAIL_ROW = DetailRowMetrics()
DETAIL_EMPTY = DetailEmptyMetrics()
DETAIL_CARD = DetailCardMetrics()

# ============================================================================
# Brief renderer (`!仓库`, default)
# ============================================================================

ROW_TOP = BRIEF_SECTION.heading_y + BRIEF_SECTION.heading_to_rows


def _brief_top_badge(canvas: Image.Image, draw: ImageDraw.ImageDraw, **kwargs) -> int:
    height = _px(BRIEF_HEADER.badge_height)
    return _draw_top_badge_core(
        canvas,
        draw,
        metrics=BRIEF_HEADER,
        right_px=_px(BRIEF_CONTENT_RIGHT),
        top_px=_px(BRIEF_HEADER.badge_center_y) - height // 2,
        **kwargs,
    )


def _fit_logical_size(
    draw: ImageDraw.ImageDraw,
    text: str,
    weight: str,
    max_size: int,
    min_size: int,
    max_width_px: int,
) -> int:
    for size in range(max_size, min_size - 1, -1):
        if _measure_text(draw, text, weight, _px(size)) <= max_width_px:
            return size
    return min_size


def _brief_header(
    canvas: Image.Image,
    draw: ImageDraw.ImageDraw,
    *,
    name: str,
    contact_text: str,
    title: str,
    vip_level: int,
    is_scout: bool,
    is_donor: bool,
) -> None:
    name_center_y = _px(BRIEF_HEADER.name_center_y)
    name_x = _px(BRIEF_CONTENT_LEFT)

    if vip_level > 0:
        level_text = f"Lv.{vip_level}"
        level_font = _font("bold", _px(BRIEF_HEADER.vip_font_size))
        level_text_w = int(round(draw.textlength(level_text, font=level_font)))
        level_pad_x = _px(BRIEF_HEADER.vip_pad_x)
        level_w = level_text_w + level_pad_x * 2
        level_h = _px(BRIEF_HEADER.vip_height)
        draw.rounded_rectangle(
            (
                name_x,
                name_center_y - level_h // 2,
                name_x + level_w,
                name_center_y + level_h // 2,
            ),
            radius=_px(BRIEF_HEADER.vip_radius),
            fill=BRIEF_P.vip_fill,
            outline=BRIEF_P.vip_border,
            width=_px(BRIEF_HEADER.vip_border_width),
        )
        draw.text(
            (name_x + level_w // 2, name_center_y - _px(BRIEF_HEADER.vip_text_nudge)),
            level_text,
            font=level_font,
            fill=BRIEF_P.vip_text,
            anchor="mm",
        )
        name_x += level_w + _px(BRIEF_HEADER.vip_gap)

    name_right = _px(BRIEF_CONTENT_RIGHT)
    if is_scout:
        left = _brief_top_badge(
            canvas, draw,
            text="侦察卫星 · 使用中",
            glyph="satellite",
            icon_color=TONES["teal"]["fg"],
            text_color=BRIEF_P.scout_text,
            fill=BRIEF_P.scout_bg,
            outline=BRIEF_P.scout_border,
        )
        name_right = left - _px(BRIEF_HEADER.badge_name_gap)
    elif is_donor:
        left = _brief_top_badge(
            canvas, draw,
            text="生草系统捐助者",
            glyph="heart",
            icon_color=BRIEF_P.donor_icon,
            text_color=BRIEF_P.donor_text,
            fill=BRIEF_P.donor_bg,
            outline=BRIEF_P.donor_border,
        )
        name_right = left - _px(BRIEF_HEADER.badge_name_gap)

    display_name = (name or "").replace("\n", " ").strip()
    if not _has_visible_text(display_name):
        display_name = _warehouse_name_from_contact(contact_text).replace("\n", " ")
    available_px = max(_px(80), min(name_right - name_x, _px(BRIEF_HEADER.name_max_width)))
    display_name, name_size_px = _fit_rich_text(
        draw, display_name, "bold", BRIEF_HEADER.name_font_size, BRIEF_HEADER.name_min_size, available_px
    )
    _draw_rich_text(
        draw, (name_x, name_center_y), display_name, "bold", name_size_px, BRIEF_P.ink, "lm"
    )

    subtitle_y = _px(BRIEF_HEADER.subtitle_center_y)
    contact = (contact_text or "").strip()
    contact_size_px = _px(BRIEF_HEADER.contact_font_size)
    contact_w = (
        int(round(_measure_text(draw, contact, "medium", contact_size_px))) if contact else 0
    )
    gap_w = _px(BRIEF_HEADER.title_contact_gap) if contact else 0
    title_max_px = max(
        _px(120),
        _px(BRIEF_CONTENT_RIGHT) - _px(BRIEF_CONTENT_LEFT) - gap_w - contact_w - _px(BRIEF_HEADER.title_reserve_slop),
    )
    display_title = (title or "用户").replace("\n", " ").strip()
    display_title, title_size_px = _fit_rich_text(
        draw, display_title, "medium",
        BRIEF_HEADER.title_font_size, BRIEF_HEADER.title_min_size, title_max_px,
    )
    title_w = int(round(_measure_text(draw, display_title, "medium", title_size_px)))
    chip_pad = _px(BRIEF_HEADER.title_chip_pad_x)
    chip_w = title_w + chip_pad * 2
    chip_h = _px(BRIEF_HEADER.title_chip_height)
    draw.rounded_rectangle(
        (
            _px(BRIEF_CONTENT_LEFT),
            subtitle_y - chip_h // 2,
            _px(BRIEF_CONTENT_LEFT) + chip_w,
            subtitle_y + chip_h // 2,
        ),
        radius=_px(BRIEF_HEADER.title_chip_radius),
        fill=BRIEF_P.title_chip_fill,
    )
    _draw_rich_text(
        draw,
        (_px(BRIEF_CONTENT_LEFT) + chip_pad, subtitle_y),
        display_title,
        "medium",
        title_size_px,
        BRIEF_P.title_chip_text,
        "lm",
    )
    if contact:
        _draw_rich_text(
            draw,
            (_px(BRIEF_CONTENT_LEFT) + chip_w + gap_w, subtitle_y),
            contact,
            "medium",
            contact_size_px,
            BRIEF_P.muted,
            "lm",
        )


def _brief_summary_panel(
    draw: ImageDraw.ImageDraw,
    *,
    kusa: int,
    adv_kusa: int,
    core_amount: int,
    daily_production: Optional[Dict[str, Any]] = None,
) -> None:
    left_px = _px(BRIEF_CONTENT_LEFT)
    right_px = _px(BRIEF_CONTENT_RIGHT)
    top_px = _px(BRIEF_SUMMARY.top)
    height_px = _px(BRIEF_SUMMARY.height)
    draw.rounded_rectangle(
        (left_px, top_px, right_px, top_px + height_px),
        radius=_px(BRIEF_SUMMARY.radius),
        fill=BRIEF_P.summary_bg,
        outline=BRIEF_P.summary_border,
        width=_px(BRIEF_SUMMARY.border_width),
    )

    inner_left = left_px + _px(BRIEF_SUMMARY.padding_x)
    inner_right = right_px - _px(BRIEF_SUMMARY.padding_x)
    label_y = top_px + _px(BRIEF_SUMMARY.label_y)
    draw.text(
        (inner_left, label_y),
        "草",
        font=_font("bold", _px(BRIEF_SUMMARY.label_font_size)),
        fill=BRIEF_P.ink,
        anchor="lm",
    )

    daily = daily_production or {}
    daily_kusa = int(daily.get("kusaAmount") or 0)
    if daily_kusa != 0:
        negative = daily_kusa < 0
        _draw_pill(
            draw,
            right_px=inner_right,
            center_y_px=label_y,
            text=f"{_format_daily_value(daily_kusa)}/日",
            font=_font("medium", _px(BRIEF_SUMMARY.daily_font_size)),
            fill=BRIEF_P.danger_bg if negative else BRIEF_P.daily_kusa_bg,
            text_fill=BRIEF_P.danger if negative else BRIEF_P.daily_kusa_text,
            pad_x=_px(BRIEF_SUMMARY.daily_pad_x),
            height_px=_px(BRIEF_SUMMARY.daily_height),
        )

    main_width = inner_right - inner_left
    main_text, main_font = _fit_text(
        draw, f"{kusa:,}", "black",
        BRIEF_SUMMARY.main_font_size, BRIEF_SUMMARY.main_min_size, main_width,
    )
    main_anchor_y = top_px + _px(BRIEF_SUMMARY.main_top)
    draw.text(
        (inner_left, main_anchor_y),
        main_text,
        font=main_font,
        fill=(
            BRIEF_P.danger if kusa < 0
            else BRIEF_P.zero_value if kusa == 0
            else BRIEF_P.ink
        ),
        anchor="la",
    )
    divider_y = top_px + _px(BRIEF_SUMMARY.divider_y)
    draw.line(
        (inner_left, divider_y, inner_right, divider_y),
        fill=BRIEF_P.summary_divider,
        width=_px(BRIEF_SUMMARY.divider_width),
    )

    column_gap = _px(BRIEF_SUMMARY.lower_gap)
    col_left = inner_left
    col_width = (inner_right - inner_left - column_gap) // 2
    col_right = col_left + col_width + column_gap

    daily_adv = int(daily.get("advKusaAmount") or 0)
    daily_core = int(daily.get("coreAmount") or 0)
    value_size = min(
        _fit_logical_size(
            draw, f"{adv_kusa:,}", "black",
            BRIEF_SUMMARY.lower_value_font_size, BRIEF_SUMMARY.lower_value_min_size, col_width,
        ),
        _fit_logical_size(
            draw, f"{core_amount:,}", "black",
            BRIEF_SUMMARY.lower_value_font_size, BRIEF_SUMMARY.lower_value_min_size, col_width,
        ),
    )

    def draw_stat(
        column_x: int,
        label: str,
        amount: int,
        daily_amount: int,
        badge_fill: Tuple[int, int, int],
        badge_text_fill: Tuple[int, int, int],
    ) -> None:
        stat_label_y = top_px + _px(BRIEF_SUMMARY.lower_label_y)
        draw.text(
            (column_x, stat_label_y),
            label,
            font=_font("bold", _px(BRIEF_SUMMARY.lower_label_font_size)),
            fill=BRIEF_P.ink,
            anchor="lm",
        )
        if daily_amount > 0:
            _draw_pill(
                draw,
                right_px=column_x + col_width,
                center_y_px=stat_label_y,
                text=f"{_format_daily_value(daily_amount)}/日",
                font=_font("medium", _px(BRIEF_SUMMARY.daily_font_size)),
                fill=badge_fill,
                text_fill=badge_text_fill,
                pad_x=_px(BRIEF_SUMMARY.daily_pad_x),
                height_px=_px(BRIEF_SUMMARY.lower_daily_height),
            )
        number_y = top_px + _px(BRIEF_SUMMARY.lower_value_y)
        draw.text(
            (column_x, number_y),
            f"{amount:,}",
            font=_font("black", _px(value_size)),
            fill=(
                BRIEF_P.danger if amount < 0
                else BRIEF_P.zero_value if amount == 0
                else BRIEF_P.ink
            ),
            anchor="la",
        )

    draw_stat(
        col_left, "草之精华", adv_kusa, daily_adv,
        TONES["teal"]["bg"], TONES["teal"]["fg"],
    )
    draw_stat(
        col_right, "自动化核心", core_amount, daily_core,
        TONES["violet"]["bg"], TONES["violet"]["fg"],
    )


def _disabled_tag_width(draw: ImageDraw.ImageDraw) -> int:
    font = _font("medium", _px(BRIEF_ROW.disabled_tag_font_size))
    return int(round(draw.textlength("停用", font=font))) + _px(BRIEF_ROW.disabled_tag_pad_x) * 2


def _draw_row(
    canvas: Image.Image,
    draw: ImageDraw.ImageDraw,
    *,
    entry: Dict[str, Any],
    kind: str,
    x: int,
    y: int,
    width: int,
    height: int,
    striped: bool,
) -> None:
    item = entry.get("item") or {}
    name = str(item.get("name") or "").replace("\n", " ").strip()
    amount = int(entry.get("amount") or 0)
    disabled = _is_disabled_controllable(entry)
    glyph, tone_name = _item_style(item)
    tone = TONES[tone_name]
    left_px, top_px = _px(x), _px(y)
    width_px, height_px = _px(width), _px(height)

    if disabled:
        draw.rounded_rectangle(
            (left_px, top_px, left_px + width_px, top_px + height_px),
            radius=_px(BRIEF_ROW.radius),
            fill=BRIEF_P.disabled_row_bg,
            outline=BRIEF_P.disabled_row_border,
            width=_px(BRIEF_ROW.border_width),
        )
    elif striped:
        draw.rounded_rectangle(
            (left_px, top_px, left_px + width_px, top_px + height_px),
            radius=_px(BRIEF_ROW.radius),
            fill=BRIEF_P.row_bg,
            outline=BRIEF_P.row_border,
            width=_px(BRIEF_ROW.border_width),
        )

    chip_px = _px(BRIEF_ROW.icon_size)
    chip_left = left_px + _px(BRIEF_ROW.padding_left)
    chip_top = top_px + (height_px - chip_px) // 2
    draw.rounded_rectangle(
        (chip_left, chip_top, chip_left + chip_px, chip_top + chip_px),
        radius=_px(BRIEF_ROW.icon_radius),
        fill=BRIEF_P.disabled_chip_bg if disabled else tone["bg"],
    )
    glyph_px = _px(BRIEF_ROW.glyph_size)
    icon = _tinted_icon(glyph, BRIEF_P.disabled_icon if disabled else tone["fg"], glyph_px)
    canvas.alpha_composite(
        icon,
        (
            chip_left + (chip_px - glyph_px) // 2,
            chip_top + (chip_px - glyph_px) // 2,
        ),
    )

    text_x = chip_left + chip_px + _px(BRIEF_ROW.icon_text_gap)
    right_px = left_px + width_px - _px(BRIEF_ROW.padding_right)
    center_y = top_px + height_px // 2
    show_amount = _should_show_amount(kind, item)

    amount_left = right_px
    if show_amount:
        amount_text = _format_item_amount(amount)
        amount_font = _font("bold", _px(BRIEF_ROW.value_font_size))
        prefix_font = _font("medium", _px(BRIEF_ROW.prefix_font_size))
        amount_w = int(round(draw.textlength(amount_text, font=amount_font)))
        prefix_w = int(round(draw.textlength("×", font=prefix_font)))
        draw.text(
            (right_px, center_y), amount_text, font=amount_font,
            fill=BRIEF_P.disabled_prefix if disabled else BRIEF_P.ink, anchor="rm",
        )
        prefix_right = right_px - amount_w - _px(BRIEF_ROW.prefix_gap)
        draw.text(
            (prefix_right, center_y),
            "×", font=prefix_font,
            fill=BRIEF_P.disabled_prefix if disabled else BRIEF_P.amount_prefix, anchor="rm",
        )
        amount_left = prefix_right - prefix_w

    tag_w = _disabled_tag_width(draw) if disabled else 0
    reserved = ((right_px - amount_left + _px(BRIEF_ROW.name_gap)) if show_amount else 0)
    if disabled:
        reserved += tag_w + _px(BRIEF_ROW.disabled_tag_gap)
    name_max_px = max(_px(40), right_px - text_x - reserved)
    min_size = (
        BRIEF_ROW.name_min_size_with_amount if show_amount
        else BRIEF_ROW.name_min_size_no_amount
    )
    shown_name, name_size_px = _fit_rich_text(
        draw, name, "bold", BRIEF_ROW.name_font_size, min_size, name_max_px
    )
    _draw_rich_text(
        draw, (text_x, center_y), shown_name, "bold", name_size_px,
        BRIEF_P.disabled_text if disabled else BRIEF_P.ink, "lm",
    )
    if disabled:
        name_w = int(round(_measure_text(draw, shown_name, "bold", name_size_px)))
        tag_left = text_x + name_w + _px(BRIEF_ROW.disabled_tag_gap)
        tag_h = _px(BRIEF_ROW.disabled_tag_height)
        draw.rounded_rectangle(
            (tag_left, center_y - tag_h // 2, tag_left + tag_w, center_y + tag_h // 2),
            radius=_px(BRIEF_ROW.disabled_tag_radius),
            fill=BRIEF_P.disabled_tag_bg,
        )
        draw.text(
            (tag_left + tag_w // 2, center_y), "停用",
            font=_font("medium", _px(BRIEF_ROW.disabled_tag_font_size)),
            fill=BRIEF_P.disabled_tag_text, anchor="mm",
        )


def _selected_brief_entries(raw_items: List[Dict[str, Any]]):
    production, facilities, g_items, props, core_amount = _split_inventory(raw_items)
    lookup = {}
    for kind, entries in (
        ("property", production),
        ("facility", facilities),
        ("g", g_items),
        ("prop", props),
    ):
        for entry in entries:
            name = str((entry.get("item") or {}).get("name") or "")
            lookup[name] = (entry, kind)
    selected = [lookup[name] for name in BRIEF_ITEMS if name in lookup]
    return selected, core_amount


def render_warehouse_brief_card(
    warehouse_data: Dict[str, Any],
    *,
    name: str,
    contact_text: str,
    title: str,
    is_scout: bool = False,
    is_donor: bool = False,
    timestamp: Optional[str] = None,
    daily_production: Optional[Dict[str, Any]] = None,
) -> bytes:
    """Return the default brief warehouse card as PNG bytes."""
    return _render_warehouse_brief_card(
        warehouse_data,
        name=name,
        contact_text=contact_text,
        title=title,
        is_scout=is_scout,
        is_donor=is_donor,
        timestamp=timestamp,
        daily_production=daily_production,
    )


def _render_warehouse_brief_card(
    warehouse_data: Dict[str, Any],
    *,
    name: str,
    contact_text: str,
    title: str,
    is_scout: bool = False,
    is_donor: bool = False,
    timestamp: Optional[str] = None,
    daily_production: Optional[Dict[str, Any]] = None,
) -> bytes:
    user = warehouse_data.get("user") or {}
    raw_items = warehouse_data.get("items") or []
    selected, core_amount = _selected_brief_entries(raw_items)

    vip_level = int(user.get("vipLevel") or 0)
    kusa = int(user.get("kusa") or 0)
    adv_kusa = int(user.get("advKusa") or 0)

    if selected:
        rows = (len(selected) + BRIEF_GRID_COLUMNS - 1) // BRIEF_GRID_COLUMNS
        content_bottom = (
            ROW_TOP
            + rows * BRIEF_SECTION.row_height
            + (rows - 1) * BRIEF_SECTION.row_gap
        )
    else:
        content_bottom = BRIEF_SUMMARY.top + BRIEF_SUMMARY.height

    footer_line_y = content_bottom + BRIEF_CARD.footer_gap
    footer_center_y = footer_line_y + BRIEF_CARD.footer_line_to_text
    hint_center_y = footer_center_y + BRIEF_CARD.footer_hint_gap
    card_bottom = hint_center_y + BRIEF_CARD.footer_hint_to_bottom
    height = int(card_bottom)
    size = (_px(BRIEF_WIDTH), _px(height))

    canvas = Image.new("RGBA", size, BRIEF_P.card_bg + (255,))
    draw = ImageDraw.Draw(canvas)
    _brief_header(
        canvas, draw,
        name=name,
        contact_text=contact_text,
        title=title,
        vip_level=vip_level,
        is_scout=is_scout,
        is_donor=is_donor,
    )
    _brief_summary_panel(
        draw,
        kusa=kusa,
        adv_kusa=adv_kusa,
        core_amount=core_amount,
        daily_production=daily_production,
    )

    if selected:
        draw.text(
            (_px(BRIEF_CONTENT_LEFT), _px(BRIEF_SECTION.heading_y)),
            "重点资产",
            font=_font("bold", _px(BRIEF_SECTION.heading_font_size)),
            fill=BRIEF_P.ink,
            anchor="lm",
        )
        for index, (entry, kind) in enumerate(selected):
            row, col = divmod(index, BRIEF_GRID_COLUMNS)
            x = BRIEF_CONTENT_LEFT + col * (BRIEF_TILE_WIDTH + BRIEF_TILE_GAP_X)
            y = ROW_TOP + row * (BRIEF_SECTION.row_height + BRIEF_SECTION.row_gap)
            _draw_row(
                canvas, draw, entry=entry, kind=kind, x=x, y=y,
                width=BRIEF_TILE_WIDTH, height=BRIEF_SECTION.row_height, striped=True,
            )

    draw.line(
        (_px(BRIEF_CONTENT_LEFT), _px(footer_line_y), _px(BRIEF_CONTENT_RIGHT), _px(footer_line_y)),
        fill=BRIEF_P.card_line,
        width=_px(BRIEF_CARD.footer_line_width),
    )
    footer_font = _font("medium", _px(BRIEF_CARD.footer_font_size))
    footer_left = "生草系统 · 侦察仓库概况" if is_scout else "生草系统 · 仓库概况"
    draw.text(
        (_px(BRIEF_CONTENT_LEFT), _px(footer_center_y)),
        footer_left,
        font=footer_font,
        fill=BRIEF_P.muted,
        anchor="lm",
    )
    draw.text(
        (_px(BRIEF_CONTENT_RIGHT), _px(footer_center_y)),
        timestamp or _timestamp_now(),
        font=footer_font,
        fill=BRIEF_P.muted,
        anchor="rm",
    )
    draw.text(
        (_px(BRIEF_WIDTH / 2), _px(hint_center_y)),
        "如需查看所有数据，使用!仓库详情",
        font=_font("medium", _px(BRIEF_CARD.footer_hint_font_size)),
        fill=BRIEF_P.muted,
        anchor="mm",
    )

    output = io.BytesIO()
    final = canvas.convert("RGB").resize((BRIEF_WIDTH, height), Image.Resampling.LANCZOS)
    final.save(output, format="PNG", optimize=False, compress_level=6)
    return output.getvalue()

# ============================================================================
# Detail renderer (`!仓库详情`)
# ============================================================================

def _detail_top_badge(
    canvas: Image.Image, draw: ImageDraw.ImageDraw, *, top_px: int, **kwargs
) -> int:
    return _draw_top_badge_core(
        canvas,
        draw,
        metrics=DETAIL_HEADER,
        right_px=_px(DETAIL_CONTENT_RIGHT),
        top_px=top_px,
        **kwargs,
    )


def _detail_header(
    canvas: Image.Image,
    draw: ImageDraw.ImageDraw,
    *,
    name: str,
    contact_text: str,
    title: str,
    vip_level: int,
    is_scout: bool,
    is_donor: bool,
) -> None:
    header_px = _px(DETAIL_HEADER_TOP)
    text_x = _px(DETAIL_CONTENT_LEFT)
    name_center_y_px = header_px + _px(DETAIL_HEADER.name_center_offset)
    name_x_px = text_x

    # VIP level is a compact inline tag in front of the name, not an avatar slot.
    if vip_level > 0:
        level_text = f"Lv.{vip_level}"
        level_font = _font("bold", _px(DETAIL_HEADER.vip_font_size))
        level_text_w = int(round(draw.textlength(level_text, font=level_font)))
        level_pad_x = _px(DETAIL_HEADER.vip_pad_x)
        level_w = level_text_w + level_pad_x * 2
        level_h = _px(DETAIL_HEADER.vip_height)
        level_left = name_x_px
        draw.rounded_rectangle(
            (
                level_left,
                name_center_y_px - level_h // 2,
                level_left + level_w,
                name_center_y_px + level_h // 2,
            ),
            radius=_px(DETAIL_HEADER.vip_radius),
            fill=DETAIL_VIP_FILL,
            outline=DETAIL_VIP_BORDER,
            width=_px(DETAIL_HEADER.badge_border_width),
        )
        draw.text(
            (level_left + level_w // 2, name_center_y_px - _px(DETAIL_HEADER.vip_text_nudge)),
            level_text,
            font=level_font,
            fill=DETAIL_VIP_TEXT,
            anchor="mm",
        )
        name_x_px = level_left + level_w + _px(DETAIL_HEADER.vip_gap)

    name_right = _px(DETAIL_CONTENT_RIGHT)
    if is_scout:
        left = _detail_top_badge(
            canvas, draw,
            text="侦察卫星 · 使用中",
            glyph="satellite",
            icon_color=TONES["teal"]["fg"],
            text_color=DETAIL_SCOUT_TEXT,
            fill=DETAIL_SCOUT_BG,
            outline=DETAIL_SCOUT_BORDER,
            top_px=header_px - _px(DETAIL_HEADER.badge_top_nudge),
        )
        name_right = left - _px(DETAIL_HEADER.badge_name_gap)
    elif is_donor:
        left = _detail_top_badge(
            canvas, draw,
            text="生草系统捐助者",
            glyph="heart",
            icon_color=DETAIL_DONOR_ICON,
            text_color=DETAIL_DONOR_TEXT,
            fill=DETAIL_DONOR_BG,
            outline=DETAIL_DONOR_BORDER,
            top_px=header_px - _px(DETAIL_HEADER.badge_top_nudge),
        )
        name_right = left - _px(DETAIL_HEADER.badge_name_gap)

    display_name = (name or "").replace("\n", " ").strip()
    if not _has_visible_text(display_name):
        display_name = _warehouse_name_from_contact(contact_text).replace("\n", " ")
    display_name, name_size_px = _fit_rich_text(
        draw, display_name, "bold", DETAIL_HEADER.name_font_size, DETAIL_HEADER.name_min_size,
        max(_px(DETAIL_HEADER.name_min_width), name_right - name_x_px)
    )
    _draw_rich_text(
        draw, (name_x_px, name_center_y_px), display_name, "bold", name_size_px, DETAIL_INK, "lm"
    )

    subtitle_center_y = header_px + _px(DETAIL_HEADER.subtitle_offset)
    contact = (contact_text or "").strip()
    contact_size_px = _px(DETAIL_HEADER.contact_font_size)
    contact_w = int(round(_measure_text(draw, contact, "medium", contact_size_px))) if contact else 0
    dot_radius = _px(DETAIL_HEADER.contact_dot_radius)
    after_chip_gap = _px(DETAIL_HEADER.contact_gap_after_chip)
    after_dot_gap = _px(DETAIL_HEADER.contact_gap_after_dot)
    reserved_after_chip = (
        after_chip_gap + dot_radius * 2 + after_dot_gap + contact_w if contact else 0
    )
    title_max_px = max(
        _px(DETAIL_HEADER.title_min_width),
        _px(DETAIL_CONTENT_RIGHT) - text_x - reserved_after_chip - _px(DETAIL_HEADER.title_reserve_slop),
    )
    display_title = (title or "用户").replace("\n", " ").strip()
    display_title, title_size_px = _fit_rich_text(
        draw, display_title, "medium",
        DETAIL_HEADER.title_font_size, DETAIL_HEADER.title_min_size, title_max_px
    )
    title_w = int(round(_measure_text(draw, display_title, "medium", title_size_px)))
    chip_pad = _px(DETAIL_HEADER.title_chip_pad_x)
    chip_w = title_w + chip_pad * 2
    chip_h = _px(DETAIL_HEADER.title_chip_height)
    chip_fill = DETAIL_SCOUT_CHIP_FILL if is_scout else DETAIL_TITLE_CHIP_FILL
    chip_text = DETAIL_SCOUT_CHIP_TEXT if is_scout else DETAIL_TITLE_CHIP_TEXT
    draw.rounded_rectangle(
        (
            text_x,
            subtitle_center_y - chip_h // 2,
            text_x + chip_w,
            subtitle_center_y + chip_h // 2,
        ),
        radius=_px(DETAIL_HEADER.title_chip_radius),
        fill=chip_fill,
    )
    _draw_rich_text(
        draw,
        (text_x + chip_pad, subtitle_center_y),
        display_title,
        "medium",
        title_size_px,
        chip_text,
        "lm",
    )

    if contact:
        cursor = text_x + chip_w
        dot_x = cursor + after_chip_gap + dot_radius
        draw.ellipse(
            (
                dot_x - dot_radius,
                subtitle_center_y - dot_radius,
                dot_x + dot_radius,
                subtitle_center_y + dot_radius,
            ),
            fill=DETAIL_SUBTITLE_DOT,
        )
        cursor = dot_x + dot_radius + after_dot_gap
        _draw_rich_text(
            draw, (cursor, subtitle_center_y), contact, "medium", contact_size_px, DETAIL_MUTED, "lm"
        )

    draw.line(
        (_px(DETAIL_CONTENT_LEFT), _px(DETAIL_HEADER_DIVIDER_Y), _px(DETAIL_CONTENT_RIGHT), _px(DETAIL_HEADER_DIVIDER_Y)),
        fill=DETAIL_CARD_LINE,
        width=_px(DETAIL_HEADER.divider_width),
    )


def _detail_summary_panel(
    canvas: Image.Image,
    draw: ImageDraw.ImageDraw,
    *,
    kusa: int,
    adv_kusa: int,
    core_amount: int,
    daily_production: Optional[Dict[str, Any]] = None,
) -> None:
    """Reference-2 hierarchy: grass hero above essence and core columns."""
    left_px = _px(DETAIL_CONTENT_LEFT)
    right_px = _px(DETAIL_CONTENT_RIGHT)
    top_px = _px(DETAIL_SUMMARY_TOP)
    height_px = _px(DETAIL_SUMMARY_HEIGHT)
    draw.rounded_rectangle(
        (left_px, top_px, right_px, top_px + height_px),
        radius=_px(DETAIL_SUMMARY.radius),
        fill=DETAIL_SUMMARY_BG,
        outline=DETAIL_SUMMARY_BORDER,
        width=_px(DETAIL_SUMMARY.border_width),
    )

    inner_left = left_px + _px(DETAIL_SUMMARY.padding_x)
    inner_right = right_px - _px(DETAIL_SUMMARY.padding_x)
    label_center_y = top_px + _px(DETAIL_SUMMARY.label_center_y)
    draw.text(
        (inner_left, label_center_y),
        "当前拥有草",
        font=_font("bold", _px(DETAIL_SUMMARY.label_font_size)),
        fill=DETAIL_INK,
        anchor="lm",
    )

    daily = daily_production or {}
    daily_kusa = int(daily.get("kusaAmount") or 0)
    if daily_kusa != 0:
        daily_text = f"{_format_daily_value(daily_kusa)}/日"
        negative = daily_kusa < 0
        _draw_pill(
            draw,
            right_px=inner_right,
            center_y_px=label_center_y,
            text=daily_text,
            font=_font("medium", _px(DETAIL_SUMMARY.daily_font_size)),
            fill=DETAIL_DANGER_BG if negative else DETAIL_DAILY_KUSA_BG,
            text_fill=DETAIL_DANGER if negative else DETAIL_DAILY_KUSA_TEXT,
            pad_x=_px(DETAIL_SUMMARY.daily_pad_x),
            height_px=_px(DETAIL_SUMMARY.daily_height),
        )

    main_width = inner_right - inner_left
    main_text, main_font = _fit_text(
        draw, f"{kusa:,}", "black",
        DETAIL_SUMMARY.main_font_size, DETAIL_SUMMARY.main_min_size, main_width
    )
    main_anchor_y = top_px + _px(DETAIL_SUMMARY.main_anchor_y)
    draw.text(
        (inner_left, main_anchor_y),
        main_text,
        font=main_font,
        fill=(
            DETAIL_DANGER if kusa < 0
            else DETAIL_ZERO_VALUE if kusa == 0
            else DETAIL_INK
        ),
        anchor="la",
    )
    divider_y = top_px + _px(DETAIL_SUMMARY.divider_y)
    draw.line(
        (inner_left, divider_y, inner_right, divider_y),
        fill=DETAIL_SUMMARY_DIVIDER,
        width=_px(DETAIL_SUMMARY.divider_width),
    )
    center_x = _px(DETAIL_WIDTH / 2)
    draw.line(
        (
            center_x,
            top_px + _px(DETAIL_SUMMARY.columns_line_top),
            center_x,
            top_px + _px(DETAIL_SUMMARY.columns_line_bottom),
        ),
        fill=DETAIL_SUMMARY_DIVIDER,
        width=_px(DETAIL_SUMMARY.divider_width),
    )

    column_gap = _px(DETAIL_SUMMARY.column_gap)
    col_left = inner_left
    col_right = center_x + column_gap
    col_width = (inner_right - inner_left - column_gap * 2) // 2

    def draw_stat(
        column_x: int,
        label: str,
        amount: int,
        daily_amount: int,
        badge_fill: Tuple[int, int, int],
        badge_text_fill: Tuple[int, int, int],
    ) -> None:
        stat_label_y = top_px + _px(DETAIL_SUMMARY.stat_label_y)
        draw.text(
            (column_x, stat_label_y),
            label,
            font=_font("bold", _px(DETAIL_SUMMARY.stat_label_font_size)),
            fill=DETAIL_INK,
            anchor="lm",
        )
        if daily_amount > 0:
            _draw_pill(
                draw,
                right_px=column_x + col_width,
                center_y_px=stat_label_y,
                text=f"{_format_daily_value(daily_amount)}/日",
                font=_font("medium", _px(DETAIL_SUMMARY.daily_font_size)),
                fill=badge_fill,
                text_fill=badge_text_fill,
                pad_x=_px(DETAIL_SUMMARY.daily_pad_x),
                height_px=_px(DETAIL_SUMMARY.daily_height),
            )

        number_text, number_font = _fit_text(
            draw, f"{amount:,}", "black",
            DETAIL_SUMMARY.stat_value_font_size, DETAIL_SUMMARY.stat_value_min_size, col_width
        )
        number_y = top_px + _px(DETAIL_SUMMARY.stat_value_y)
        draw.text(
            (column_x, number_y),
            number_text,
            font=number_font,
            fill=(
                DETAIL_DANGER if amount < 0
                else DETAIL_ZERO_VALUE if amount == 0
                else DETAIL_INK
            ),
            anchor="la",
        )

    daily_adv = int(daily.get("advKusaAmount") or 0)
    daily_core = int(daily.get("coreAmount") or 0)
    draw_stat(
        col_left, "草之精华", adv_kusa, daily_adv,
        TONES["teal"]["bg"], TONES["teal"]["fg"],
    )
    draw_stat(
        col_right, "自动化核心", core_amount, daily_core,
        TONES["violet"]["bg"], TONES["violet"]["fg"],
    )


def _draw_section_header(
    draw: ImageDraw.ImageDraw,
    *,
    top: int,
    title: str,
) -> None:
    center_y = _px(top + DETAIL_SECTION.header_center_offset)
    draw.text(
        (_px(DETAIL_CONTENT_LEFT), center_y),
        title,
        font=_font("bold", _px(DETAIL_SECTION.title_font_size)),
        fill=DETAIL_INK,
        anchor="lm",
    )


def _choose_tile_font_sizes(
    draw: ImageDraw.ImageDraw,
    display_name: str,
    amount_text: str,
    *,
    show_amount: bool,
    status_reserve_px: int,
    total_width_px: int,
):
    """Choose balanced name/amount sizes so long names and large counts coexist."""
    if not show_amount:
        for name_size in range(DETAIL_ROW.name_font_size, DETAIL_ROW.name_min_size_no_amount - 1, -1):
            if _measure_text(draw, display_name, "bold", _px(name_size)) <= total_width_px - status_reserve_px:
                return name_size, None, None
        return None

    name_gap = _px(DETAIL_ROW.name_gap)
    amount_gap = _px(DETAIL_ROW.amount_gap)
    best = None
    best_score = None
    for amount_size in range(DETAIL_ROW.amount_font_size, DETAIL_ROW.amount_min_size - 1, -1):
        prefix_size = max(DETAIL_ROW.prefix_min_size, amount_size - DETAIL_ROW.prefix_size_delta)
        amount_font = _font("bold", _px(amount_size))
        prefix_font = _font("medium", _px(prefix_size))
        amount_w = int(round(draw.textlength(amount_text, font=amount_font)))
        prefix_w = int(round(draw.textlength("×", font=prefix_font)))
        name_budget_px = (
            total_width_px
            - status_reserve_px
            - name_gap
            - (prefix_w + amount_gap + amount_w)
        )
        if name_budget_px <= 0:
            continue
        for name_size in range(DETAIL_ROW.name_font_size, DETAIL_ROW.name_min_size_with_amount - 1, -1):
            name_w = _measure_text(draw, display_name, "bold", _px(name_size))
            if name_w <= name_budget_px:
                score = (min(amount_size, name_size), amount_size + name_size)
                if best_score is None or score > best_score:
                    best_score = score
                    best = (name_size, amount_size, prefix_size)
                break
    return best


def _draw_item_tile(
    canvas: Image.Image,
    draw: ImageDraw.ImageDraw,
    *,
    entry: Dict[str, Any],
    left: int,
    top: int,
    show_amount: bool = True,
) -> None:
    item = entry.get("item") or {}
    display_name = str(item.get("name") or "未命名物品").replace("\n", " ").strip()
    glyph, tone_name = _item_style(item)
    tone = TONES[tone_name]
    disabled = _is_disabled_controllable(entry)

    left_px = _px(left)
    top_px = _px(top)
    width_px = _px(DETAIL_TILE_WIDTH)
    height_px = _px(DETAIL_TILE_HEIGHT)
    draw.rounded_rectangle(
        (left_px, top_px, left_px + width_px, top_px + height_px),
        radius=_px(DETAIL_ROW.radius),
        fill=DETAIL_DISABLED_ROW_BG if disabled else DETAIL_ROW_BG,
        outline=DETAIL_DISABLED_ROW_BORDER if disabled else DETAIL_ROW_BORDER,
        width=_px(DETAIL_ROW.border_width),
    )

    chip_size = DETAIL_ROW.icon_size
    chip_left = left_px + _px(DETAIL_ROW.padding_left)
    chip_top = top_px + _px((DETAIL_TILE_HEIGHT - chip_size) / 2)
    chip_size_px = _px(chip_size)
    draw.rounded_rectangle(
        (chip_left, chip_top, chip_left + chip_size_px, chip_top + chip_size_px),
        radius=_px(DETAIL_ROW.icon_radius),
        fill=DETAIL_DISABLED_CHIP_BG if disabled else tone["bg"],
    )
    glyph_px = _px(DETAIL_ROW.glyph_size)
    canvas.alpha_composite(
        _tinted_icon(glyph, DETAIL_DISABLED_ICON if disabled else tone["fg"], glyph_px),
        (
            chip_left + _px((chip_size - DETAIL_ROW.glyph_size) / 2),
            chip_top + _px((chip_size - DETAIL_ROW.glyph_size) / 2),
        ),
    )

    center_y_px = top_px + height_px // 2
    text_x_px = chip_left + chip_size_px + _px(DETAIL_ROW.icon_text_gap)
    right_px = left_px + width_px - _px(DETAIL_ROW.padding_right)

    status_reserve_px = 0
    tag_text = "停用"
    tag_font = _font("medium", _px(DETAIL_ROW.tag_font_size))
    tag_pad_x = _px(DETAIL_ROW.tag_pad_x)
    tag_gap = _px(DETAIL_ROW.tag_gap)
    tag_h = _px(DETAIL_ROW.tag_height)
    tag_w = 0
    if disabled:
        tag_w = int(round(draw.textlength(tag_text, font=tag_font))) + tag_pad_x * 2
        status_reserve_px = tag_gap + tag_w

    amount_str = _format_item_amount(int(entry.get("amount") or 0))
    choice = _choose_tile_font_sizes(
        draw,
        display_name,
        amount_str,
        show_amount=show_amount,
        status_reserve_px=status_reserve_px,
        total_width_px=right_px - text_x_px,
    )
    amount_fill = DETAIL_DISABLED_TEXT if disabled else DETAIL_INK
    prefix_fill = DETAIL_DISABLED_PREFIX if disabled else DETAIL_AMOUNT_PREFIX
    amount_gap = _px(DETAIL_ROW.amount_gap)
    prefix = "×"
    shown_name = display_name
    if choice is not None:
        name_logical, amount_logical, prefix_logical = choice
        name_size_px = _px(name_logical)
        if show_amount:
            amount_font = _font("bold", _px(amount_logical))
            prefix_font = _font("medium", _px(prefix_logical))
            amount_w = int(round(draw.textlength(amount_str, font=amount_font)))
            prefix_w = int(round(draw.textlength(prefix, font=prefix_font)))
            draw.text(
                (right_px, center_y_px),
                amount_str,
                font=amount_font,
                fill=amount_fill,
                anchor="rm",
            )
            prefix_right = right_px - amount_w - amount_gap
            draw.text(
                (prefix_right, center_y_px),
                prefix,
                font=prefix_font,
                fill=prefix_fill,
                anchor="rm",
            )
    else:
        # Only pathologically long names/numbers reach this fallback.
        name_right_px = right_px
        if show_amount:
            amount_text, amount_font = _fit_text(
                draw, amount_str, "bold",
                DETAIL_ROW.amount_font_size, DETAIL_ROW.fallback_amount_min_size,
                _px(DETAIL_ROW.fallback_amount_max_width)
            )
            amount_w = int(round(draw.textlength(amount_text, font=amount_font)))
            prefix_font = _font("medium", _px(DETAIL_ROW.fallback_prefix_font_size))
            prefix_w = int(round(draw.textlength(prefix, font=prefix_font)))
            draw.text(
                (right_px, center_y_px), amount_text, font=amount_font, fill=amount_fill, anchor="rm"
            )
            prefix_right = right_px - amount_w - amount_gap
            draw.text(
                (prefix_right, center_y_px),
                prefix, font=prefix_font, fill=prefix_fill, anchor="rm"
            )
            name_right_px = prefix_right - prefix_w - _px(DETAIL_ROW.name_gap)
        name_max_px = max(
            _px(DETAIL_ROW.fallback_name_min_width),
            name_right_px - text_x_px - status_reserve_px,
        )
        shown_name, name_size_px = _fit_rich_text(
            draw, display_name, "bold",
            DETAIL_ROW.name_font_size, DETAIL_ROW.fallback_name_min_size, name_max_px
        )

    name_fill = DETAIL_DISABLED_TEXT if disabled else DETAIL_INK
    _draw_rich_text(
        draw, (text_x_px, center_y_px), shown_name, "bold", name_size_px, name_fill, "lm"
    )
    if disabled:
        after_name_x = text_x_px + int(
            round(_measure_text(draw, shown_name, "bold", name_size_px))
        )
        tag_left = after_name_x + tag_gap
        draw.rounded_rectangle(
            (
                tag_left,
                center_y_px - tag_h // 2,
                tag_left + tag_w,
                center_y_px + tag_h // 2,
            ),
            radius=_px(DETAIL_ROW.tag_radius),
            fill=DETAIL_DISABLED_TAG_BG,
        )
        draw.text(
            (tag_left + tag_w // 2, center_y_px - _px(DETAIL_ROW.tag_text_nudge)),
            tag_text,
            font=tag_font,
            fill=DETAIL_DISABLED_TAG_TEXT,
            anchor="mm",
        )


def _draw_g_row(
    canvas: Image.Image,
    draw: ImageDraw.ImageDraw,
    *,
    entry: Dict[str, Any],
    top: int,
) -> None:
    item = entry.get("item") or {}
    left_px = _px(DETAIL_CONTENT_LEFT)
    top_px = _px(top)
    width_px = _px(DETAIL_CONTENT_WIDTH)
    height_px = _px(DETAIL_G_ROW_HEIGHT)
    draw.rounded_rectangle(
        (left_px, top_px, left_px + width_px, top_px + height_px),
        radius=_px(DETAIL_ROW.radius),
        fill=DETAIL_G_BG,
        outline=DETAIL_G_BORDER,
        width=_px(DETAIL_ROW.border_width),
    )

    center_y_px = top_px + height_px // 2
    badge_px = _px(DETAIL_ROW.icon_size)
    badge_left = left_px + _px(DETAIL_ROW.padding_left)
    badge_top = center_y_px - badge_px // 2
    draw.rounded_rectangle(
        (badge_left, badge_top, badge_left + badge_px, badge_top + badge_px),
        radius=_px(DETAIL_ROW.icon_radius),
        fill=DETAIL_G_BADGE_BG,
    )
    draw.text(
        (badge_left + badge_px // 2, badge_top + badge_px // 2 - _px(DETAIL_ROW.badge_text_nudge)),
        "G",
        font=_font("black", _px(DETAIL_ROW.badge_font_size)),
        fill=DETAIL_WHITE,
        anchor="mm",
    )

    name_text = _g_row_name(str(item.get("name") or "G"))
    name_x_px = badge_left + badge_px + _px(DETAIL_ROW.icon_text_gap)
    right_px = left_px + width_px - _px(DETAIL_ROW.padding_right)
    amount_text, amount_font = _fit_text(
        draw, _format_exact_amount(int(entry.get("amount") or 0)), "bold",
        DETAIL_ROW.amount_font_size, DETAIL_ROW.g_amount_min_size, _px(DETAIL_ROW.g_amount_max_width)
    )
    amount_w = int(round(draw.textlength(amount_text, font=amount_font)))
    prefix_font = _font("medium", _px(DETAIL_ROW.fallback_prefix_font_size))
    prefix_w = int(round(draw.textlength("×", font=prefix_font)))
    amount_gap = _px(DETAIL_ROW.amount_gap)
    draw.text(
        (right_px, center_y_px), amount_text, font=amount_font, fill=DETAIL_G_ACCENT, anchor="rm"
    )
    prefix_right = right_px - amount_w - amount_gap
    draw.text(
        (prefix_right, center_y_px),
        "×", font=prefix_font, fill=DETAIL_G_PREFIX, anchor="rm"
    )

    name_max_px = max(
        _px(DETAIL_ROW.g_name_min_width),
        prefix_right - prefix_w - _px(DETAIL_ROW.name_gap) - name_x_px,
    )
    name_text, name_size_px = _fit_rich_text(
        draw, name_text, "bold",
        DETAIL_ROW.name_font_size, DETAIL_ROW.g_name_min_size, name_max_px
    )
    _draw_rich_text(
        draw, (name_x_px, center_y_px), name_text, "bold", name_size_px, DETAIL_G_TEXT, "lm"
    )


def _draw_empty_state(
    canvas: Image.Image,
    draw: ImageDraw.ImageDraw,
    *,
    top: int,
    core_only: bool = False,
) -> None:
    center_x = _px(DETAIL_WIDTH / 2)
    halo_center_y = _px(top + DETAIL_EMPTY.halo_offset_y)
    outer_radius = _px(DETAIL_EMPTY.outer_radius)
    draw.ellipse(
        (
            center_x - outer_radius,
            halo_center_y - outer_radius,
            center_x + outer_radius,
            halo_center_y + outer_radius,
        ),
        fill=DETAIL_EMPTY_HALO_OUTER,
    )
    inner_radius = _px(DETAIL_EMPTY.inner_radius)
    draw.ellipse(
        (
            center_x - inner_radius,
            halo_center_y - inner_radius,
            center_x + inner_radius,
            halo_center_y + inner_radius,
        ),
        fill=DETAIL_EMPTY_HALO_INNER,
        outline=DETAIL_EMPTY_HALO_BORDER,
        width=_px(DETAIL_EMPTY.halo_border_width),
    )
    glyph_px = _px(DETAIL_EMPTY.glyph_size)
    canvas.alpha_composite(
        _tinted_icon("sprout", TONES["green"]["fg"], glyph_px),
        (center_x - glyph_px // 2, halo_center_y - glyph_px // 2),
    )
    draw.text(
        (_px(DETAIL_WIDTH / 2), _px(top + DETAIL_EMPTY.title_offset_y)),
        "暂无其他资产与道具" if core_only else "仓库还是空的",
        font=_font("bold", _px(DETAIL_EMPTY.title_font_size)),
        fill=DETAIL_INK,
        anchor="mm",
    )
    draw.text(
        (_px(DETAIL_WIDTH / 2), _px(top + DETAIL_EMPTY.subtitle_offset_y)),
        "自动化核心已在上方单独展示，其余仓格还空着。" if core_only else "去百草园种下第一株草，慢慢把它装满吧。",
        font=_font("medium", _px(DETAIL_EMPTY.subtitle_font_size)),
        fill=DETAIL_MUTED,
        anchor="mm",
    )


def render_warehouse_detail_card(
    warehouse_data: Dict[str, Any],
    *,
    name: str,
    contact_text: str,
    title: str,
    is_scout: bool = False,
    is_donor: bool = False,
    timestamp: Optional[str] = None,
    daily_production: Optional[Dict[str, Any]] = None,
) -> bytes:
    """Return a compact PNG card for the warehouse payload."""
    return _render_warehouse_detail_card(
        warehouse_data,
        name=name,
        contact_text=contact_text,
        title=title,
        is_scout=is_scout,
        is_donor=is_donor,
        timestamp=timestamp,
        daily_production=daily_production,
    )


def _render_warehouse_detail_card(
    warehouse_data: Dict[str, Any],
    *,
    name: str,
    contact_text: str,
    title: str,
    is_scout: bool = False,
    is_donor: bool = False,
    timestamp: Optional[str] = None,
    daily_production: Optional[Dict[str, Any]] = None,
) -> bytes:
    user = warehouse_data.get("user") or {}
    raw_items = warehouse_data.get("items") or []
    production, facilities, g_items, props, core_amount = _split_inventory(raw_items)

    vip_level = int(user.get("vipLevel") or 0)
    kusa = int(user.get("kusa") or 0)
    adv_kusa = int(user.get("advKusa") or 0)

    section_specs = (
        ("property", "生产资产", production),
        ("facility", "设施", facilities),
        ("g", "G市持仓", g_items),
        ("prop", "当前道具", props),
    )
    layouts: List[Dict[str, Any]] = []
    y = DETAIL_SUMMARY_TOP + DETAIL_SUMMARY_HEIGHT + DETAIL_SECTION_GAP
    empty_top = None
    if not production and not facilities and not g_items and not props:
        empty_top = y
        content_bottom = y + DETAIL_EMPTY_HEIGHT
    else:
        for kind, section_title, entries in section_specs:
            if not entries:
                continue
            header_top = y
            grid_top = header_top + DETAIL_SECTION_HEADER_HEIGHT
            boxes: List[Tuple[int, int, Dict[str, Any]]] = []
            if kind == "g":
                for index, entry in enumerate(entries):
                    boxes.append((DETAIL_CONTENT_LEFT, grid_top + index * (DETAIL_G_ROW_HEIGHT + DETAIL_G_ROW_GAP), entry))
                grid_height = len(entries) * DETAIL_G_ROW_HEIGHT + (len(entries) - 1) * DETAIL_G_ROW_GAP
            else:
                for index, entry in enumerate(entries):
                    row, col = divmod(index, 2)
                    left = DETAIL_CONTENT_LEFT + col * (DETAIL_TILE_WIDTH + DETAIL_TILE_GAP_X)
                    top = grid_top + row * (DETAIL_TILE_HEIGHT + DETAIL_TILE_GAP_Y)
                    boxes.append((left, top, entry))
                rows = math.ceil(len(entries) / 2)
                grid_height = rows * DETAIL_TILE_HEIGHT + (rows - 1) * DETAIL_TILE_GAP_Y
            grid_bottom = grid_top + grid_height
            layouts.append(
                {
                    "kind": kind,
                    "title": section_title,
                    "header_top": header_top,
                    "boxes": boxes,
                }
            )
            content_bottom = grid_bottom
            y = grid_bottom + DETAIL_SECTION_GAP

    footer_line_y = content_bottom + DETAIL_CARD.footer_gap
    footer_center_y = footer_line_y + DETAIL_CARD.footer_line_to_text
    card_bottom = footer_center_y + DETAIL_CARD.footer_text_to_bottom
    height = int(card_bottom)
    size = (_px(DETAIL_WIDTH), _px(height))

    canvas = Image.new("RGBA", size, DETAIL_CARD_BG + (255,))
    draw = ImageDraw.Draw(canvas)

    _detail_header(
        canvas, draw,
        name=name,
        contact_text=contact_text,
        title=title,
        vip_level=vip_level,
        is_scout=is_scout,
        is_donor=is_donor,
    )

    _detail_summary_panel(
        canvas, draw,
        kusa=kusa,
        adv_kusa=adv_kusa,
        core_amount=core_amount,
        daily_production=daily_production,
    )

    if empty_top is not None:
        _draw_empty_state(canvas, draw, top=empty_top, core_only=core_amount > 0)
    else:
        for layout in layouts:
            _draw_section_header(
                draw,
                top=layout["header_top"],
                title=layout["title"],
            )
            for left, top, entry in layout["boxes"]:
                if layout["kind"] == "g":
                    _draw_g_row(canvas, draw, entry=entry, top=top)
                else:
                    item = entry.get("item") or {}
                    show_amount = _should_show_amount(layout["kind"], item)
                    _draw_item_tile(
                        canvas, draw, entry=entry, left=left, top=top, show_amount=show_amount
                    )

    draw.line(
        (_px(DETAIL_CONTENT_LEFT), _px(footer_line_y), _px(DETAIL_CONTENT_RIGHT), _px(footer_line_y)),
        fill=DETAIL_CARD_LINE,
        width=_px(DETAIL_CARD.footer_line_width),
    )
    footer_font = _font("medium", _px(DETAIL_CARD.footer_font_size))
    footer_left = "生草系统 · 侦察仓库详情" if is_scout else "生草系统 · 仓库详情"
    draw.text(
        (_px(DETAIL_CONTENT_LEFT), _px(footer_center_y)),
        footer_left,
        font=footer_font,
        fill=DETAIL_MUTED,
        anchor="lm",
    )
    draw.text(
        (_px(DETAIL_CONTENT_RIGHT), _px(footer_center_y)),
        timestamp or _timestamp_now(),
        font=footer_font,
        fill=DETAIL_MUTED,
        anchor="rm",
    )

    output = io.BytesIO()
    final = canvas.convert("RGB").resize((DETAIL_WIDTH, height), Image.Resampling.LANCZOS)
    final.save(output, format="PNG", optimize=False, compress_level=6)
    return output.getvalue()
