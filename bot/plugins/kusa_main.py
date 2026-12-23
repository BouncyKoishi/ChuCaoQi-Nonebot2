"""
生草系统核心插件 - NoneBot2 版本
包含仓库、能力、称号、改名、草转让等核心功能
支持 OneBot V11 和 QQ 官方 Bot 双平台
"""

import dataclasses
import re
import string
import random
import asyncio
from typing import Dict
from datetime import datetime

from reloader import bound_kusa_command as on_command
from nonebot.log import logger
from nonebot.params import CommandArg
from nonebot.adapters import Message, Bot

import core.db.kusa_system as base_db
import core.db.kusa_item as item_db
import core.db.kusa_field as field_db
import core.db.user as user_db
from utils import convertNumStrToInt, parse_transfer_target_args, parse_qq_arg
from kusa_base import plugin_config, send_private_msg, send_group_msg
from core.services import WarehouseService
from core.services.industrial_service import IndustrialService
from core.services.warehouse_service import VIP_TITLE_NAMES
from multi_platform import send_finish, get_current_platform, push_main_group_at
from platform_context import Ctx
from renderers.delivery import send_card
from renderers.warehouse_card import (
    render_warehouse_brief_card,
    render_warehouse_detail_card,
    warehouse_display_name,
)
from . import scheduler


from .kusa_statistics import getKusaAdvRank


@dataclasses.dataclass
class KusaEnvelopeInfo:
    """草包信息"""
    userId: int
    participantIds: set
    kusaLimit: int
    userLimit: int
    startTime: datetime
    maxGot: int
    maxUserId: int


kusa_envelope_dict: Dict[str, KusaEnvelopeInfo] = {}


async def stop_envelope(envelope_id: str):
    """结束草包"""
    global kusa_envelope_dict
    if envelope_id not in kusa_envelope_dict:
        return

    envelope_info = kusa_envelope_dict.pop(envelope_id)
    user = await base_db.getKusaUser(envelope_info.userId)
    user_qq = await user_db.getRealQQByUserId(envelope_info.userId)
    user_name = user.name if user and user.name else (user_qq or str(envelope_info.userId))
    user_title = user.title if user and user.title else ""
    display_name = f"「{user_title}」{user_name}" if user_title else user_name

    if envelope_info.userLimit == 0:
        max_user = await base_db.getKusaUser(envelope_info.maxUserId)
        max_user_qq = await user_db.getRealQQByUserId(envelope_info.maxUserId)
        max_user_name = max_user.name if max_user and max_user.name else (max_user_qq or str(envelope_info.maxUserId))
        max_user_title = max_user.title if max_user and max_user.title else ""
        max_display_name = f"「{max_user_title}」{max_user_name}" if max_user_title else max_user_name
        d_time = datetime.now() - envelope_info.startTime
        s_total = int(d_time.total_seconds())
        await send_group_msg(
            plugin_config.get('group', {}).get('main'),
            f'玩家 {display_name} 发的草包已被抢完，耗时{s_total // 60}min{s_total % 60}s\n'
            f'玩家 {max_display_name} 是手气王，抢到了{envelope_info.maxGot}草'
        )
    else:
        await base_db.changeKusa(envelope_info.userId, envelope_info.kusaLimit)
        await send_group_msg(
            plugin_config.get('group', {}).get('main'),
            f'玩家 {display_name} 发的草包超时未抢完，剩余{envelope_info.kusaLimit}草已退回'
        )


async def stop_envelope_timer(duration: int, envelope_id: str):
    """草包定时器"""
    await asyncio.sleep(duration)
    await stop_envelope(envelope_id)


warehouse_cmd = on_command("仓库", priority=5, block=True)
warehouse_detail_cmd = on_command("仓库详情", priority=5, block=True)


def _warehouse_display_title(user: dict) -> str:
    """称号优先；未设置时沿用信息员等级称号。"""
    if user.get('title'):
        return user['title']
    level = int(user.get('vipLevel') or 0)
    if 0 <= level < len(VIP_TITLE_NAMES):
        return VIP_TITLE_NAMES[level]
    return '用户'


def _format_warehouse_fallback(warehouse_data: dict) -> str:
    """图片渲染失败时使用精简文字版，避免图片指令完全无响应。"""
    user = warehouse_data['user']
    items = warehouse_data['items']
    lines = [f"当前拥有草: {user['kusa']:,}"]
    if user.get('advKusa'):
        lines.append(f"当前拥有草之精华: {user['advKusa']:,}")

    assets = [item for item in items if item['item']['type'] in ('财产', 'G')]
    if assets:
        lines.extend([
            '',
            '当前财产：',
            ', '.join(f"{item['item']['name']} * {item['amount']}" for item in assets),
        ])

    props = [item for item in items if item['item']['type'] == '道具']
    if props:
        prop_parts = []
        for item in props:
            amount_suffix = f" * {item['amount']}" if item['amount'] != 1 else ''
            prop_parts.append(f"{item['item']['name']}{amount_suffix}")
        lines.extend(['', '当前道具：', ', '.join(prop_parts)])

    return '\n'.join(lines)


async def _get_warehouse_overview(user_id: int):
    """图片指令所需的数据编排：仓库快照 + 可缺省的日产预估。"""
    result = await WarehouseService.get_warehouse_info(userId=user_id)
    daily_production = None
    if not result.get('error'):
        try:
            daily_production = await IndustrialService.calculate_daily_production(userId=user_id)
        except Exception:
            logger.exception('[仓库] 计算日产预估失败，卡片将不显示日产信息')
    return result, daily_production


async def _handle_warehouse_card(ctx: Ctx, args: Message, matcher, renderer):
    """处理仓库图片指令的公共流程；简要版与详情版只在渲染器和匹配器上不同。"""
    user_id = await ctx.get_user_id(auto_create=True)
    stripped_arg = args.extract_plain_text().strip()
    target_qq, target_id = parse_transfer_target_args(stripped_arg)

    if target_qq or target_id:
        watcher_id = user_id
        recce_item_amount = await item_db.getItemAmount(watcher_id, '侦察凭证')
        if not recce_item_amount:
            await send_finish(matcher, '你当前不能查看别人的仓库！请到商店购买侦察凭证。')
            return

        if target_id:
            target_user = await WarehouseService.get_transfer_target_by_id(target_id)
        else:
            target_user = await WarehouseService.get_transfer_target_by_qq(str(target_qq))

        if not target_user:
            await send_finish(matcher, '你想查看的对象并没有生草账户！')
            return

        result, daily_production = await _get_warehouse_overview(target_user.id)
        user = result['user']
        display_name = warehouse_display_name(
            user.get('name'), user.get('qq'), user.get('userId')
        )

        output = '[侦察卫星使用中]\n'
        if user['name']:
            output += f"{user['name']}({user['qq']})的仓库状况如下：\n"
        elif user['qq']:
            output += f"{user['qq']}的仓库状况如下：\n"
        else:
            output += f"用户{user['userId']}的仓库状况如下：\n"
        output += _format_warehouse_fallback(result)
        contact_text = f"QQ {user['qq']}" if user['qq'] else f"UID {user['userId']}"
        await item_db.changeItemAmount(watcher_id, '侦察凭证', -1)
        await send_card(
            ctx,
            matcher,
            renderer,
            fallback_text=output,
            quoted=False,
            warehouse_data=result,
            name=display_name,
            contact_text=contact_text,
            title=_warehouse_display_title(user),
            is_scout=True,
            daily_production=daily_production,
        )
    else:
        result, daily_production = await _get_warehouse_overview(user_id)
        user = result['user']

        donate_amount = await base_db.getDonateAmount(user_id)
        display_title = _warehouse_display_title(user)
        output = '感谢您，生草系统的捐助者!\n' if donate_amount else ''
        output += f"Lv{user['vipLevel']} " if user['vipLevel'] else ''
        output += f"{display_title} "
        user_qq = await user_db.getRealQQByUserId(user_id)
        # 名字栏：昵称 > 绑定QQ > UIDX；不再使用 ctx.nickname 或“未命名”占位。
        user_name = warehouse_display_name(user.get('name'), user_qq, user_id)
        output += f"{user_name}({user_qq or user_id})\n"
        output += _format_warehouse_fallback(result)
        contact_text = f"QQ {user_qq}" if user_qq else f"UID {user_id}"
        await send_card(
            ctx,
            matcher,
            renderer,
            fallback_text=output,
            quoted=False,
            warehouse_data=result,
            name=user_name,
            contact_text=contact_text,
            title=display_title,
            is_donor=bool(donate_amount),
            daily_production=daily_production,
        )



@warehouse_cmd.handle()
async def handle_warehouse(ctx: Ctx, args: Message = CommandArg()):
    """处理默认的仓库简要卡片指令。"""
    await _handle_warehouse_card(ctx, args, warehouse_cmd, render_warehouse_brief_card)


@warehouse_detail_cmd.handle()
async def handle_warehouse_detail(ctx: Ctx, args: Message = CommandArg()):
    """处理仓库完整详情卡片指令。"""
    await _handle_warehouse_card(ctx, args, warehouse_detail_cmd, render_warehouse_detail_card)


ability_cmd = on_command("能力", priority=5, block=True)

@ability_cmd.handle()
async def handle_ability(ctx: Ctx):
    """处理能力命令"""
    user_id = await ctx.get_user_id(auto_create=True)
    items_skill = await item_db.getItemsByType("能力")
    items_drawing = await item_db.getItemsByType("图纸")

    if not items_skill and not items_drawing:
        await send_finish(ability_cmd, '当前没有任何能力或图纸！')
        return

    output = ''
    if items_skill:
        output += f'你当前所拥有的能力：\n'
        skill_list = []
        for item in items_skill:
            item_amount = await item_db.getItemAmount(user_id, item.name)
            if item_amount != 0:
                skill_list.append(item.name)
        if skill_list:
            output += ', '.join(skill_list)

    if items_drawing:
        output += '\n\n' if output else ''
        output += f'你当前所拥有的图纸：\n'
        drawing_list = []
        for item in items_drawing:
            item_amount = await item_db.getItemAmount(user_id, item.name)
            if item_amount != 0:
                drawing_list.append(item.name)
        if drawing_list:
            output += ', '.join(drawing_list)

    if not output:
        output = '当前没有任何能力或图纸！'

    await ctx.finish_quoted(ability_cmd, output)


change_name_cmd = on_command("改名", priority=5, block=True)

@change_name_cmd.handle()
async def handle_change_name(ctx: Ctx, args: Message = CommandArg()):
    """处理改名命令"""
    user_id = await ctx.get_user_id(auto_create=True)
    stripped_arg = args.extract_plain_text().strip()

    if stripped_arg:
        if len(stripped_arg) <= 25:
            result = await WarehouseService.change_name(userId=user_id, name=stripped_arg)
            if result['success']:
                await send_finish(change_name_cmd, result['message'])
            else:
                await send_finish(change_name_cmd, '改名失败')
        else:
            await send_finish(change_name_cmd, '名字太长了^ ^')


title_cmd = on_command("称号", priority=5, block=True)

@title_cmd.handle()
async def handle_title(ctx: Ctx):
    """处理称号命令"""
    user_id = await ctx.get_user_id(auto_create=True)
    item_title = await item_db.getItemsByType("称号")

    if not item_title:
        await send_finish(title_cmd, '当前没有任何称号！')
        return

    own_title = []
    for item in item_title:
        item_amount = await item_db.getItemAmount(user_id, item.name)
        if item_amount != 0:
            own_title.append(item.name)

    if not own_title:
        await send_finish(title_cmd, '当前没有任何可用称号！')
        return

    output = f'你当前可用的称号：{", ".join(own_title)}'
    output += f'\n可使用"!修改称号"指令来更改当前展示的称号。'
    await ctx.finish_quoted(title_cmd, output)


change_title_cmd = on_command("修改称号", priority=5, block=True)

@change_title_cmd.handle()
async def handle_change_title(ctx: Ctx, args: Message = CommandArg()):
    """处理修改称号命令"""
    user_id = await ctx.get_user_id(auto_create=True)
    stripped_arg = args.extract_plain_text().strip()

    if not stripped_arg:
        result = await WarehouseService.change_title(userId=user_id, title=None)
        await send_finish(change_title_cmd, result['message'] if result['success'] else '修改失败')
        return

    item = await item_db.getItem(stripped_arg)
    if not item or item.type != '称号':
        await send_finish(change_title_cmd, '你想使用的称号不存在^ ^')
        return

    item_amount = await item_db.getItemAmount(user_id, stripped_arg)
    if not item_amount:
        await send_finish(change_title_cmd, '你没有这个称号^ ^')
        return

    result = await WarehouseService.change_title(userId=user_id, title=stripped_arg)
    if result['success']:
        await send_finish(change_title_cmd, result['message'])
    else:
        await send_finish(change_title_cmd, '修改失败')


flag_list_cmd = on_command("配置列表", priority=5, block=True)

@flag_list_cmd.handle()
async def handle_flag_list(ctx: Ctx):
    """处理配置列表命令"""
    user_id = await ctx.get_user_id(auto_create=True)
    flag_list = await base_db.getFlagList()
    output = ""
    for flag in flag_list:
        flag_value = await base_db.getFlagValue(user_id, flag.name)
        flag_type = 'on' if flag_value else 'off'
        output += f'{flag.name}: {flag_type}\n'
    await ctx.finish_quoted(flag_list_cmd, output[:-1])


flag_set_cmd = on_command("配置", priority=5, block=True)

@flag_set_cmd.handle()
async def handle_flag_set(ctx: Ctx, args: Message = CommandArg()):
    """处理配置命令"""
    user_id = await ctx.get_user_id(auto_create=True)
    stripped_arg = args.extract_plain_text().strip()

    if not stripped_arg:
        help_str = '使用方法：\n!配置 [配置名] [on/off]\n使用 !配置列表 查看当前配置情况'
        await send_finish(flag_set_cmd, help_str)
        return

    # 解析与校验参数（不抛会干扰后续的异常，全部在 try 外处理）
    parts = stripped_arg.split()
    if len(parts) != 2:
        await send_finish(flag_set_cmd, '参数格式错误，请使用：!配置 [配置名] [on/off]')
        return
    flag_name, flag_type = parts
    if flag_type.lower() not in ['on', 'off']:
        await send_finish(flag_set_cmd, '参数错误，请使用 on 或 off')
        return
    flag_value = 1 if flag_type.lower() == 'on' else 0

    # 仅 setFlag 放入 try：send_finish 抛的 FinishedException 不会被意外捕获
    try:
        await base_db.setFlag(user_id, flag_name, flag_value)
    except Exception as e:
        if 'Config Error' in str(e) or '无此公共参数' in str(e):
            # 未找到配置项：直接展示当前全部配置项及状态，无需用户再查一次
            flag_list = await base_db.getFlagList()
            output = '没有找到该配置项。\n当前用户的配置如下：\n'
            for flag in flag_list:
                flag_value = await base_db.getFlagValue(user_id, flag.name)
                flag_type = 'on' if flag_value else 'off'
                output += f'{flag.name}: {flag_type}\n'
            await send_finish(flag_set_cmd, output.rstrip('\n'))
        else:
            await send_finish(flag_set_cmd, f'设置失败：{e}')
        return

    await send_finish(flag_set_cmd, '设置成功！')


kusa_ban_cmd = on_command("口球", priority=5, block=True)


def _ban_fail_text(reason) -> str:
    if reason == 'no_permission':
        return '口球失败：机器人不是管理员或没有权限'
    if reason == 'rate_limited':
        return '口球失败：操作太频繁，请稍后再试'
    if reason == 'invalid_target':
        return '口球失败：无法识别目标成员'
    return f'口球失败：{reason or "未知错误"}'


async def _handle_kusa_ban_qqbot(ctx: Ctx, user_id: int, seconds_match):
    """官bot 口球：目标只能由 @成员 指定（平台只提供 member_openid）"""
    mentions = ctx.mentions
    if len(mentions) != 1:
        hint = '一次只能口球一个人，请只 @ 一个成员' if mentions else '未识别到目标成员，请 @ 要口球的成员'
        await send_finish(kusa_ban_cmd, f'{hint}\n正确格式：!口球 @成员 sec=秒数')
        return
    if not seconds_match:
        await send_finish(kusa_ban_cmd, '参数不正确，正确格式：!口球 @成员 sec=秒数')
        return

    target = mentions[0]
    seconds = int(seconds_match.group(0))

    if seconds <= 0:
        result = await ctx.ban(0, target)
        status_msg = '已解除相关人员的口球(如果有的话)' if result.ok else _ban_fail_text(result.reason)
    else:
        if not await base_db.deductKusa(user_id, seconds):
            await send_finish(kusa_ban_cmd, '你不够草^ ^')
            return
        result = await ctx.ban(seconds, target)
        if not result.ok:
            # 口球失败退还草，避免扣了草但没生效
            await base_db.changeKusa(user_id, seconds)
            await send_finish(kusa_ban_cmd, _ban_fail_text(result.reason))
            return
        status_msg = '已经送出^ ^'

    await send_finish(kusa_ban_cmd, status_msg)


@kusa_ban_cmd.handle()
async def handle_kusa_ban(
    bot: Bot,
    ctx: Ctx,
    args: Message = CommandArg()
):
    """处理口球命令"""
    if not ctx.capabilities.can_ban:
        await send_finish(kusa_ban_cmd, '该功能暂不支持当前平台')
        return

    user_id = await ctx.get_user_id(auto_create=False)
    if not user_id:
        await send_finish(kusa_ban_cmd, '获取用户信息失败')
        return

    stripped_arg = args.extract_plain_text().strip()
    seconds_match = re.search(r'(?<=(sec|SEC)=)\d+', stripped_arg)

    if ctx.platform == 'qqbot':
        await _handle_kusa_ban_qqbot(ctx, user_id, seconds_match)
        return

    group_id = int(ctx.group_id) if ctx.group_id else None
    if not group_id:
        await send_finish(kusa_ban_cmd, '获取用户信息失败')
        return

    status_msg = '已经送出^ ^'
    receiver_qq = parse_qq_arg(stripped_arg)

    if receiver_qq and seconds_match:
        seconds = int(seconds_match.group(0))

        if seconds > 0:
            cost_kusa = seconds
            if await base_db.deductKusa(user_id, cost_kusa):
                await bot.set_group_ban(group_id=group_id, user_id=receiver_qq, duration=seconds)
            else:
                status_msg = '你不够草^ ^'
        else:
            await bot.set_group_ban(group_id=group_id, user_id=receiver_qq, duration=seconds)
            status_msg = '已解除相关人员的口球(如果有的话)'
    else:
        status_msg = '参数不正确，正确格式：!口球 qq=QQ号 sec=秒数'

    await send_finish(kusa_ban_cmd, status_msg)


transfer_kusa_cmd = on_command("草转让", priority=5, block=True)

@transfer_kusa_cmd.handle()
async def handle_transfer_kusa(ctx: Ctx, args: Message = CommandArg()):
    """处理草转让命令
    
    支持格式：
    - 草转让 qq=123456 kusa=1000
    - 草转让 id=227 kusa=1000
    - 当qq和id同时传入时，以id为准
    """
    user_id = await ctx.get_user_id(auto_create=True)
    stripped_arg = args.extract_plain_text().strip()

    receiver_qq, receiver_id = parse_transfer_target_args(stripped_arg)
    transfer_kusa_match = re.search(r'(?<=(kusa|Kusa|KUSA)=)[\d,]+[kmbKMB]?', stripped_arg)
    transfer_kusa = convertNumStrToInt(transfer_kusa_match.group(0)) if transfer_kusa_match else 0

    # 检查目标用户
    target_user = None
    if receiver_id:
        target_user = await WarehouseService.get_transfer_target_by_id(receiver_id)
    elif receiver_qq:
        target_user = await WarehouseService.get_transfer_target_by_qq(str(receiver_qq))
    else:
        await send_finish(transfer_kusa_cmd, '需要被转让人的QQ号(qq=xxx)或用户ID(id=xxx)！正确格式：!草转让 qq=QQ号 kusa=草数 或 !草转让 id=用户ID kusa=草数')
        return

    if not transfer_kusa:
        await send_finish(transfer_kusa_cmd, '待转让的草数不合法！正确格式：!草转让 qq=QQ号 kusa=草数 或 !草转让 id=用户ID kusa=草数')
        return

    if not target_user:
        await send_finish(transfer_kusa_cmd, '你想转让的对象并没有生草账户！')
        return

    result = await WarehouseService.transfer_kusa(userId=user_id, target_userId=target_user.id, amount=transfer_kusa)

    if not result['success']:
        if result['error'] == 'TARGET_NOT_FOUND':
            await send_finish(transfer_kusa_cmd, '你想转让的对象并没有生草账户！')
        elif result['error'] == 'INSUFFICIENT_KUSA':
            await send_finish(transfer_kusa_cmd, '你不够草^ ^')
        else:
            await send_finish(transfer_kusa_cmd, '转让失败')
        return

    sender = await base_db.getKusaUser(user_id)
    sender_name = sender.name if sender and sender.name else ctx.nickname
    user_qq = await user_db.getRealQQByUserId(user_id)
    announce = f'{sender_name}({user_qq or user_id})转让了{transfer_kusa}个草给你！'
    has_send_private = False
    if transfer_kusa >= 10000 and await base_db.getFlagValue(target_user.id, '收到转让时提示'):
        # 官机私聊对普通用户不可用，改在主群 @ 受让方
        if get_current_platform() == 'qqbot':
            has_send_private = await push_main_group_at(target_user.id, announce)
        else:
            has_send_private = await send_private_msg(target_user.id, announce)
    status_msg = '转让成功！' if has_send_private else '转让成功！(未通知被转让者)'

    await send_finish(transfer_kusa_cmd, status_msg)


compress_kusa_cmd = on_command("草压缩", priority=5, block=True)

@compress_kusa_cmd.handle()
async def handle_compress_kusa(ctx: Ctx, args: Message = CommandArg()):
    """处理草压缩命令"""
    user_id = await ctx.get_user_id(auto_create=True)
    stripped_arg = args.extract_plain_text().strip()

    kusa_adv_gain = int(stripped_arg) if stripped_arg else 1
    kusa_adv_gain = abs(kusa_adv_gain)

    result = await WarehouseService.compress_kusa(userId=user_id, adv_amount=kusa_adv_gain)

    if not result['success']:
        if result['error'] == 'NO_BASE':
            await send_finish(compress_kusa_cmd, '你没有草压缩基地，无法使用本指令！')
        elif result['error'] == 'INSUFFICIENT_KUSA':
            await send_finish(compress_kusa_cmd, '你不够草^ ^')
        else:
            await send_finish(compress_kusa_cmd, '压缩失败')
        return

    await send_finish(compress_kusa_cmd, result['message'])


give_envelope_cmd = on_command("发草包", priority=5, block=True)

@give_envelope_cmd.handle()
async def handle_give_envelope(ctx: Ctx, args: Message = CommandArg()):
    """处理发草包命令"""
    global kusa_envelope_dict

    user_id = await ctx.get_user_id(auto_create=True)
    group_key = ctx.group_key
    main_group = plugin_config.get('group', {}).get('main')

    if not group_key or group_key != str(main_group):
        await send_finish(give_envelope_cmd, '只能在除草器主群中进行发草包^ ^')
        return

    stripped_arg = args.extract_plain_text().strip()
    number_match = re.search(r'(?<=(num|Num|NUM)=)\d+', stripped_arg)
    total_kusa_match = re.search(r'(?<=(kusa|Kusa|KUSA)=)\d+[kmbKMB]?', stripped_arg)

    number = int(number_match.group(0)) if number_match else None
    total_kusa = convertNumStrToInt(total_kusa_match.group(0)) if total_kusa_match else 0

    if not number and not total_kusa:
        await send_finish(give_envelope_cmd, '参数不正确，正确格式：!发草包 num=人数 kusa=草数')
        return
    if not number:
        await send_finish(give_envelope_cmd, '缺少草包个数(num)，正确格式：!发草包 num=人数 kusa=草数')
        return
    if number <= 0:
        await send_finish(give_envelope_cmd, '草包个数不合法！')
        return
    if total_kusa < number:
        await send_finish(give_envelope_cmd, '待发的草数不合法！需大于等于人数，正确格式：!发草包 num=人数 kusa=草数')
        return

    if not await base_db.deductKusa(user_id, total_kusa):
        await send_finish(give_envelope_cmd, '你不够草^ ^')
        return

    envelope_info = KusaEnvelopeInfo(
        userId=user_id,
        participantIds=set(),
        kusaLimit=total_kusa,
        userLimit=number,
        maxGot=0,
        maxUserId=0,
        startTime=datetime.now()
    )

    envelope_id = str(user_id) + "_" + ''.join(random.choice(string.ascii_letters) for _ in range(8))
    asyncio.create_task(stop_envelope_timer(3600, envelope_id))
    kusa_envelope_dict[envelope_id] = envelope_info

    await send_finish(give_envelope_cmd, f'发出总额为{total_kusa}的{number}人草包成功！')


grab_envelope_cmd = on_command("抢草包", priority=5, block=True)

@grab_envelope_cmd.handle()
async def handle_grab_envelope(ctx: Ctx):
    """处理抢草包命令"""
    global kusa_envelope_dict

    user_id = await ctx.get_user_id(auto_create=True)
    group_key = ctx.group_key
    main_group = plugin_config.get('group', {}).get('main')

    if not group_key or group_key != str(main_group):
        await send_finish(grab_envelope_cmd, '只能在除草器主群中进行抢草包^ ^')
        return

    if not kusa_envelope_dict:
        await ctx.finish_quoted(grab_envelope_cmd, '当前没有草包^ ^')
        return

    from core.db.user import getUnifiedUser
    unified_user = await getUnifiedUser(user_id)
    if unified_user and unified_user.relatedUserId:
        pass

    has_got_flag, output_strs, stop_ids = False, [], []

    for envelope_id, envelope_info in kusa_envelope_dict.items():
        if user_id in envelope_info.participantIds:
            has_got_flag = True
            continue

        if envelope_info.userLimit > 1:
            max_kusa = (envelope_info.kusaLimit - envelope_info.userLimit) / envelope_info.userLimit * 2
            max_kusa = 1 if random.random() < 0.01 else max_kusa
            kusa_got = random.randint(1, max(int(max_kusa), 1))
        else:
            kusa_got = envelope_info.kusaLimit

        envelope_info.kusaLimit -= kusa_got
        envelope_info.userLimit -= 1
        envelope_info.participantIds.add(user_id)
        await base_db.changeKusa(user_id, kusa_got)

        if kusa_got > envelope_info.maxGot:
            envelope_info.maxGot = kusa_got
            envelope_info.maxUserId = user_id

        output_strs.append(f'你抢到了{kusa_got}草！')
        if envelope_info.userLimit <= 0:
            stop_ids.append(envelope_id)

    try:
        if output_strs:
            await ctx.finish_quoted(grab_envelope_cmd, '\n'.join(output_strs))
        elif has_got_flag:
            await ctx.finish_quoted(grab_envelope_cmd, '你已经抢过草包了^ ^')
    finally:
        for envelope_id in stop_ids:
            await stop_envelope(envelope_id)


vip_upgrade_cmd = on_command("信息员升级", priority=5, block=True)

@vip_upgrade_cmd.handle()
async def handle_vip_upgrade(ctx: Ctx):
    """处理信息员升级命令"""
    user_id = await ctx.get_user_id(auto_create=True)
    result = await WarehouseService.upgrade_vip(user_id)

    if result['success']:
        await send_finish(vip_upgrade_cmd, f"获取成功！你成为了{VIP_TITLE_NAMES[result['newLevel']]}！")
    else:
        message = result.get('message') or result.get('errorMsg') or '升级失败'
        if result.get('error') in ('INSUFFICIENT_KUSA', 'INSUFFICIENT_ADV_KUSA'):
            message += '^ ^'
        await send_finish(vip_upgrade_cmd, message)


vip_upgrade_2_cmd = on_command("进阶信息员升级", priority=5, block=True)

@vip_upgrade_2_cmd.handle()
async def handle_vip_upgrade_2(ctx: Ctx):
    """处理进阶信息员升级命令"""
    user_id = await ctx.get_user_id(auto_create=True)
    result = await WarehouseService.advanced_upgrade_vip(user_id)

    if result['success']:
        await send_finish(vip_upgrade_2_cmd, f"获取成功！你成为了{VIP_TITLE_NAMES[result['newLevel']]}！")
    else:
        message = result.get('message') or result.get('errorMsg') or '升级失败'
        if result.get('error') in ('INSUFFICIENT_KUSA', 'INSUFFICIENT_ADV_KUSA'):
            message += '^ ^'
        await send_finish(vip_upgrade_2_cmd, message)


if scheduler:
    @scheduler.scheduled_job('cron', hour=4, misfire_grace_time=500)
    async def daily_report_runner():
        """生草日报"""
        from core.services import FarmService
        from datetime import datetime
        now = datetime.now()
        today_start = datetime(now.year, now.month, now.day, 0, 0, 0)
        stats = await FarmService.get_grass_stats(period='昨日')
        t = stats['total']
        max_times, max_kusa, max_adv_kusa, max_avg_adv_kusa, max_once_adv_kusa = await field_db.kusaFarmChampion(endTime=today_start, interval=86400)

        output_str = f"昨日生草统计:\n" \
                     f"总生草次数: {t['count']}\n" \
                     f"总草产量: {round(t['sumKusa'] / 1000000, 2)}m\n" \
                     f"总草之精华产量: {t['sumAdvKusa']}\n"

        if max_times and max_times.get('count'):
            user1 = await base_db.getKusaUser(max_times['userId'])
            user_name1 = user1.name if user1 and user1.name else str(max_times['userId'])
            user2 = await base_db.getKusaUser(max_kusa['userId'])
            user_name2 = user2.name if user2 and user2.name else str(max_kusa['userId'])
            user3 = await base_db.getKusaUser(max_adv_kusa['userId'])
            user_name3 = user3.name if user3 and user3.name else str(max_adv_kusa['userId'])
            user4 = await base_db.getKusaUser(max_avg_adv_kusa['userId'])
            user_name4 = user4.name if user4 and user4.name else str(max_avg_adv_kusa['userId'])
            user5 = await base_db.getKusaUser(max_once_adv_kusa['userId'])
            user_name5 = user5.name if user5 and user5.name else str(max_once_adv_kusa['userId'])

            output_str += f"\n" \
                          f"生草次数最多: {user_name1}({max_times['count']}次)\n" \
                          f"获得草最多: {user_name2}(共{round((max_kusa.get('sumKusa') or 0) / 1000000, 2)}m草)\n" \
                          f"获得草之精华最多: {user_name3}(共{max_adv_kusa.get('sumAdvKusa') or 0}草精)\n" \
                          f"平均草之精华最多: {user_name4}(平均{round(max_avg_adv_kusa.get('avgAdvKusa') or 0, 2)}草精)\n" \
                          f"单次草之精华最多: {user_name5}({max_once_adv_kusa.get('maxAdvKusa') or 0}草精)"

        main_group = plugin_config.get('group', {}).get('main')
        await send_group_msg(main_group, output_str)

    @scheduler.scheduled_job('cron', hour=4, minute=1, day_of_week='mon', misfire_grace_time=500)
    async def weekly_report_runner():
        """生草周报"""
        from core.services import FarmService
        from datetime import datetime, timedelta
        now = datetime.now()
        today_start = datetime(now.year, now.month, now.day, 0, 0, 0)
        monday_start = today_start - timedelta(days=now.weekday())
        stats = await FarmService.get_grass_stats(period='上周')
        t = stats['total']
        max_times, max_kusa, max_adv_kusa, max_avg_adv_kusa, max_once_adv_kusa = await field_db.kusaFarmChampion(endTime=monday_start, interval=604800)

        output_str = f"上周生草统计:\n" \
                     f"总生草次数: {t['count']}\n" \
                     f"总草产量: {round(t['sumKusa'] / 1000000, 2)}m\n" \
                     f"总草之精华产量: {t['sumAdvKusa']}\n"

        if max_times and max_times.get('count'):
            user1 = await base_db.getKusaUser(max_times['userId'])
            user_name1 = user1.name if user1 and user1.name else str(max_times['userId'])
            user2 = await base_db.getKusaUser(max_kusa['userId'])
            user_name2 = user2.name if user2 and user2.name else str(max_kusa['userId'])
            user3 = await base_db.getKusaUser(max_adv_kusa['userId'])
            user_name3 = user3.name if user3 and user3.name else str(max_adv_kusa['userId'])
            user4 = await base_db.getKusaUser(max_avg_adv_kusa['userId'])
            user_name4 = user4.name if user4 and user4.name else str(max_avg_adv_kusa['userId'])
            user5 = await base_db.getKusaUser(max_once_adv_kusa['userId'])
            user_name5 = user5.name if user5 and user5.name else str(max_once_adv_kusa['userId'])

            output_str += f"\n" \
                          f"生草次数最多: {user_name1}({max_times['count']}次)\n" \
                          f"获得草最多: {user_name2}(共{round((max_kusa.get('sumKusa') or 0) / 1000000, 2)}m草)\n" \
                          f"获得草之精华最多: {user_name3}(共{max_adv_kusa.get('sumAdvKusa') or 0}草精)\n" \
                          f"平均草之精华最多: {user_name4}(平均{round(max_avg_adv_kusa.get('avgAdvKusa') or 0, 2)}草精)\n" \
                          f"单次草之精华最多: {user_name5}({max_once_adv_kusa.get('maxAdvKusa') or 0}草精)"

        main_group = plugin_config.get('group', {}).get('main')
        await send_group_msg(main_group, output_str)

    @scheduler.scheduled_job('cron', hour=4, minute=2, day_of_week='mon', misfire_grace_time=500)
    async def weekly_adv_report_runner():
        """每周草精总榜"""
        output_str = '总草精排行榜：' + await getKusaAdvRank()
        main_group = plugin_config.get('group', {}).get('main')
        await send_group_msg(main_group, output_str)
