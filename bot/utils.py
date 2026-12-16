import re
import traceback

from nonebot import get_driver
from nonebot.adapters.onebot.v11.exception import ActionFailed
from multi_platform import get_napcat_bot

groupMemberInfoCache = {}


def has_command_prefix(text: str) -> bool:
    """判断纯文本是否以业务指令前缀开头

    业务前缀取 NoneBot 的 command_start 配置（不含 reply_commands 的 #），
    约定前缀为单字符。
    """
    if not text:
        return False
    return text.lstrip()[:1] in get_driver().config.command_start


# 综合bot权限和被禁言者权限判断禁言能否被执行
async def checkBanAvailable(targetId, groupId):
    bot = get_napcat_bot()
    if not bot:
        return False
    botBaseInfo = await bot.get_login_info()
    if botBaseInfo['user_id'] == targetId:
        return False
    try:
        botInfo = await getGroupMemberInfoFromCache(bot, groupId, botBaseInfo['user_id'])
        targetInfo = await getGroupMemberInfoFromCache(bot, groupId, targetId)
        if not botInfo or not targetInfo:
            return False
        if botInfo['role'] == 'member':
            return False
        if targetInfo['role'] == 'owner':
            return False
        if botInfo['role'] == 'admin' and targetInfo['role'] == 'admin':
            return False
        return True
    except ActionFailed as e:
        traceback.print_exc()
        print(f'Error: cqHttpApi(GetGroupMemberInfo) not available')
        return False


async def getGroupMemberInfoFromCache(bot, groupId, userId):
    global groupMemberInfoCache
    cacheKey = f'{groupId}_{userId}'
    if cacheKey in groupMemberInfoCache:
        return groupMemberInfoCache[cacheKey]
    try:
        memberInfo = await bot.get_group_member_info(group_id=groupId, user_id=userId)
        groupMemberInfoCache[cacheKey] = memberInfo
        return memberInfo
    except ActionFailed as e:
        traceback.print_exc()
        print(f'Error: cqHttpApi(GetGroupMemberInfo) not available')
        return None


def nameDetailSplit(strippedText):
    if not strippedText:
        return "", ""
    colonEnIndex = strippedText.find(":")
    colonCnIndex = strippedText.find("：")
    colonEnIndex = len(strippedText) if colonEnIndex == -1 else colonEnIndex
    colonCnIndex = len(strippedText) if colonCnIndex == -1 else colonCnIndex
    # 英文冒号
    if colonEnIndex < colonCnIndex:
        return strippedText.split(':', 1)
    # 中文冒号
    if colonCnIndex < colonEnIndex:
        return strippedText.split('：', 1)
    # 没有冒号
    return strippedText, ""


async def get_group_member_nickname(bot, group_id: int, user_id: int) -> str:
    """获取群成员昵称，优先用群名片"""
    info = await getGroupMemberInfoFromCache(bot, group_id, user_id)
    if info:
        return info.get('card') or info.get('nickname') or str(user_id)
    return str(user_id)


def parse_qq_arg(text: str):
    """解析指令文本中的 qq= 参数，未传入时返回 None"""
    qq_match = re.search(r'(?<=(QQ|qq)=)\d+', text)
    return int(qq_match.group(0)) if qq_match else None


def parse_transfer_target_args(text: str):
    """解析指令文本中的转让对象参数 qq=/id=

    用于仓库查询与草/物品转让指令。qq 与 id 同时传入时以 id 为准，
    由调用方按 id 优先的顺序取值。返回 (qq, id)，未传入的项为 None。
    """
    id_match = re.search(r'(?<=(ID|id)=)\d+', text)
    target_id = int(id_match.group(0)) if id_match else None
    return parse_qq_arg(text), target_id


# 支持k,m,b单位的数字字符串转换为int
def convertNumStrToInt(numStr):
    match = re.search(r'([\d,]+)([kmbKMB]?)', numStr)
    if match:
        numberPart = int(match.group(1).replace(',', ''))
        unit = match.group(2)
        if unit == 'k' or unit == 'K':
            return numberPart * 1_000
        elif unit == 'm' or unit == 'M':
            return numberPart * 1_000_000
        elif unit == 'b' or unit == 'B':
            return numberPart * 1_000_000_000
        else:
            return numberPart
    else:
        return None


