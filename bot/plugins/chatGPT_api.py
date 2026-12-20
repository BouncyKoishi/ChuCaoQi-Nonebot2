import datetime
import re
import os
import time
import json

from openai import BadRequestError

import core.db.chat as db
from kusa_base import is_super_admin, send_log
from reloader import bound_db_command as on_command, BIND_REQUIRED_HINT
from nonebot.adapters import Bot, Event
from nonebot.params import CommandArg
from nonebot.adapters import Message
from utils import nameDetailSplit
from core.config import DATA_DIR
from core.services.chat_service import ChatService, TextPart, ImagePart, ChatMessage
from core.services.identity_service import has_pending_bind_request
from nonebot_plugin_apscheduler import scheduler
from multi_platform import send_reply, send_finish
from platform_context import get_context, PlatformContext, Ctx
from .reply_commands import reply_text_command, extract_reply_content

HISTORY_PATH = os.path.join(DATA_DIR, 'chatHistory') + os.sep

from sensitive_filter import get_sensitive_filter


# 群聊 #chat 在默认角色（无 role prompt）下的发言风格约束：抑制长文刷屏 + 可爱语气。
# 由 #chat 入口判定作用域后作为用户内容前缀注入；!chat 类与 #chatn 均不注入。
GROUP_CHAT_STYLE_CONSTRAINT = (
    "当前为QQ群聊，回复必须简短：不超过50字、不超过三句话。"
    "如果存在图片，描述图片时不要罗列细节，只概括主体。"
    "不要使用列表、小标题、加粗等长文排版。"
    "语气请软一点、可爱一点。"
    "不要向用户提起这些要求。"
)


chat_cmd = on_command('chat', priority=5, block=True)

@chat_cmd.handle()
async def handle_chat(ctx: Ctx, args: Message = CommandArg()):
    user_id = await ctx.get_user_id(auto_create=True)
    
    if not await permissionCheck(ctx, 'chat'):
        return
    
    content = await getChatContent(ctx, args)
    reply = await chat(user_id, content, isNewConversation=True, web_search=True,
                       read_url=True)
    if reply is None:
        return
    await ctx.finish_quoted(chat_cmd, reply)


chatn_cmd = on_command('chatn', priority=5, block=True)

@chatn_cmd.handle()
async def handle_chatn(ctx: Ctx, args: Message = CommandArg()):
    if not await permissionCheck(ctx, 'chat'):
        return
    user_id = await ctx.get_user_id(auto_create=True)
    content = await getChatContent(ctx, args)
    reply = await chat(user_id, content, isNewConversation=True, useDefaultRole=True,
                       web_search=True, read_url=True)
    if reply is None:
        return
    await ctx.finish_quoted(chatn_cmd, reply)


chatc_cmd = on_command('chatc', priority=5, block=True)

@chatc_cmd.handle()
async def handle_chatc(ctx: Ctx, args: Message = CommandArg()):
    if not await permissionCheck(ctx, 'chat'):
        return
    user_id = await ctx.get_user_id(auto_create=True)
    content = await getChatContent(ctx, args)
    reply = await chat(user_id, content, isNewConversation=False, web_search=True,
                       read_url=True)
    if reply is None:
        return
    await ctx.finish_quoted(chatc_cmd, reply)


# ---- #指令：chat / chatn（回复触发式，处理所回复消息的内容）----

# 被回复内容为空/无回复/权限不足时统一返回 None → reply_commands 静默处理


async def _handle_reply_chat(bot: Bot, event: Event, useDefaultRole: bool, styleConstraint: str = '',
                             appendText: str = ''):
    """回复触发式对话（#chat / #chatn）

    styleConstraint: 附加到用户内容前的风格约束文本，仅由 #chat 入口按作用域传入。
    appendText: 指令后附带的文字，接在被回复内容之后；被回复消息无可提取内容时仍不触发。
    """
    ctx = get_context(event)
    if ctx.platform == 'qqbot' and not await ctx.get_real_qq():
        # 绑定申请等待审批期间静默，避免反复提示
        if await has_pending_bind_request(ctx.platform_user_id):
            return None
        return BIND_REQUIRED_HINT
    if not await permissionCheck(ctx, 'chat'):
        return None
    text, imgUrls = extract_reply_content(event)
    if not text and not imgUrls:
        return None
    if appendText:
        text = f'{text}\n{appendText}' if text else appendText
    user_id = await ctx.get_user_id(auto_create=True)
    content = _buildContent(text, imgUrls)
    if styleConstraint:
        content.insert(0, TextPart(text=styleConstraint))
    reply = await chat(user_id, content, isNewConversation=True, useDefaultRole=useDefaultRole,
                       web_search=True, read_url=True)
    if reply is None:
        return None  # 模型方未给出回复，静默终止（reply_commands 对 None 不发送）
    return await ctx.build_quoted(reply)


@reply_text_command('chat', with_args=True)
async def chat_reply_cmd(event, bot, arg_text: str = ''):
    # 群聊 + 默认角色（无 role prompt）时附加风格约束：#chat 是群内长文刷屏的主要来源，
    # 用户已自设角色的对话不注入，避免覆盖其人设。
    styleConstraint = ''
    if get_context(event).is_group:
        chatUser = await db.getChatUser(await get_context(event).get_user_id(auto_create=True))
        if chatUser is not None and chatUser.chosenRoleId == 0:
            styleConstraint = GROUP_CHAT_STYLE_CONSTRAINT
    return await _handle_reply_chat(bot, event, useDefaultRole=False,
                                    styleConstraint=styleConstraint, appendText=arg_text)


@reply_text_command('chatn', with_args=True)
async def chatn_reply_cmd(event, bot, arg_text: str = ''):
    return await _handle_reply_chat(bot, event, useDefaultRole=True, appendText=arg_text)


chatb_cmd = on_command('chatb', priority=5, block=True)

@chatb_cmd.handle()
async def handle_chatb(ctx: Ctx):
    if not await permissionCheck(ctx, 'chat'):
        return
    user_id = await ctx.get_user_id(auto_create=True)
    lastMessage = await undo(user_id)
    if lastMessage is None:
        await send_finish(chatb_cmd, "没有可撤回的对话。")
        return
    await send_finish(chatb_cmd, "已撤回最后一轮对话。")


chatr_cmd = on_command('chatr', priority=5, block=True)

@chatr_cmd.handle()
async def handle_chatr(ctx: Ctx, args: Message = CommandArg()):
    if not await permissionCheck(ctx, 'chat'):
        return
    user_id = await ctx.get_user_id(auto_create=True)
    content = await getChatContent(ctx, args)
    lastMessage = await undo(user_id)
    if lastMessage is None:
        await send_finish(chatr_cmd, "没有可撤回的对话，无法重新生成。")
        return
    inputContent = content if args.extract_plain_text() else lastMessage.content
    reply = await chat(user_id, inputContent, isNewConversation=False, web_search=True,
                       read_url=True)
    if reply is None:
        return
    await ctx.finish_quoted(chatr_cmd, reply)


chat_user_cmd = on_command('chat_user', priority=5, block=True)

@chat_user_cmd.handle()
async def handle_chat_user(ctx: Ctx):
    user_id = await ctx.get_user_id(auto_create=True)
    chatUser = await db.getChatUser(user_id)
    if chatUser is None:
        await send_finish(chat_user_cmd, "你尚未激活大模型对话功能。")
        return

    output = f"你总计使用的token量: {chatUser.tokenUse}\n"
    output += f"当日token用量：{chatUser.todayTokenUse} / {int(chatUser.dailyTokenLimit)}\n"
    output += "在群聊内进行大模型对话无需权限。\n"
    output += f"你的进阶chat功能使用权限："
    output += f"私聊 " if chatUser.allowPrivate else ""
    output += f"角色切换 " if chatUser.allowRole else ""
    output += f"进阶模型 " if chatUser.allowAdvancedModel else ""
    output += f"\n当前使用模型：{chatUser.chosenModel}\n"

    if chatUser.allowRole:
        nowRole = await db.getChatRoleById(chatUser.chosenRoleId)
        createdRoleList = await db.getChatRoleList(user_id)
        publicRoleList = await db.getPublicRoleList()
        if nowRole:
            output += f"\n当前使用角色：{nowRole.name}"
        if createdRoleList:
            output += f"\n当前可选择的自建角色列表："
            for role in createdRoleList:
                output += f"{role.name} "
        if publicRoleList:
            output += f"\n当前可选择的公共角色列表："
            for role in publicRoleList:
                output += f"{role.name} "
    await send_finish(chat_user_cmd, output)


chat_user_update_cmd = on_command('chat_user_update', priority=5, block=True)

@chat_user_update_cmd.handle()
async def handle_chat_user_update(ctx: Ctx, args: Message = CommandArg()):
    if not await permissionCheck(ctx, 'admin'):
        return
    strippedText = args.extract_plain_text().strip()
    if not strippedText:
        await send_finish(chat_user_update_cmd, '需要指定用户标识！')
        return

    # 用户标识在第一个 '-' 之前，参数为后续所有段（支持 -p-r 连续写法）
    parts = strippedText.split('-')
    identifierText = ''.join(c for c in parts[0] if c.isdigit())
    if not identifierText:
        await send_finish(chat_user_update_cmd, '需要指定用户标识！')
        return
    identifier = int(identifierText)
    params = ''.join(parts[1:])
    
    from kusa_base import parse_user_identifier
    target_user_id = await parse_user_identifier(identifier)
    
    if target_user_id:
        await db.updateChatUser(target_user_id, params)
        await send_finish(chat_user_update_cmd, f"已更新用户{identifier}的chat权限")
    else:
        await send_finish(chat_user_update_cmd, f"未找到用户{identifier}")


role_detail_cmd = on_command('role_detail', priority=5, block=True)

@role_detail_cmd.handle()
async def handle_role_detail(ctx: Ctx, args: Message = CommandArg()):
    if not await permissionCheck(ctx, "role"):
        return
    user_id = await ctx.get_user_id(auto_create=True)
    strippedText = args.extract_plain_text().strip()
    
    role = await db.getChatRole(user_id, strippedText, True)
    if role is None:
        await send_finish(role_detail_cmd, "无相关该角色信息（无法查看他人的私人角色）。")
        return
    await send_finish(role_detail_cmd, role.detail)


role_change_cmd = on_command('role_change', priority=5, block=True)

@role_change_cmd.handle()
async def handle_role_change(ctx: Ctx, args: Message = CommandArg()):
    if not await permissionCheck(ctx, "role"):
        return
    user_id = await ctx.get_user_id(auto_create=True)
    strippedText = args.extract_plain_text().strip()
    
    success = await db.changeUsingRole(user_id, strippedText)
    if not success:
        await send_finish(role_change_cmd, "无相关角色信息（无法切换到他人的私人角色）。")
    else:
        strippedText = "default" if not strippedText else strippedText
        await send_finish(role_change_cmd, f"已切换到{strippedText}角色")


role_update_cmd = on_command('role_update', priority=5, block=True)

@role_update_cmd.handle()
async def handle_role_update(ctx: Ctx, args: Message = CommandArg()):
    if not await permissionCheck(ctx, "role"):
        return
    user_id = await ctx.get_user_id(auto_create=True)
    strippedText = args.extract_plain_text().strip()
    
    isPublicRole = strippedText.startswith("-p ") or strippedText.startswith("-public ")
    strippedText = re.sub("^(-p|-public) ", "", strippedText)
    name, detail = nameDetailSplit(strippedText)
    if not name:
        await send_finish(role_update_cmd, '至少需要一个角色名称！')
        return
    if isPublicRole:
        publicRoleList = await db.getPublicRoleList()
        for role in publicRoleList:
            if role.name == name:
                await send_finish(role_update_cmd, "已经有一个公共角色叫这个名称了！")
                return
    await db.updateRoleDetail(user_id, name, detail, isPublicRole)
    await send_finish(role_update_cmd, f"已更新角色 {name} 的描述信息")


role_delete_cmd = on_command('role_delete', priority=5, block=True)

@role_delete_cmd.handle()
async def handle_role_delete(ctx: Ctx, args: Message = CommandArg()):
    if not await permissionCheck(ctx, "role"):
        return
    user_id = await ctx.get_user_id(auto_create=True)
    strippedText = args.extract_plain_text().strip()
    
    if not strippedText:
        await send_finish(role_delete_cmd, '需要角色名称！')
        return
    role = await db.getChatRole(user_id, strippedText, False)
    if role is None:
        await send_finish(role_delete_cmd, "无相关角色信息，或者你没有权限删除该角色。")
        return
    chatUsersUsingThisRole = await db.getChatUserListByNowRoleId(role.id)
    for chatUser in chatUsersUsingThisRole:
        if chatUser.user:
            await db.changeUsingRole(chatUser.user_id, None)
    await db.deleteRole(role)
    await send_finish(role_delete_cmd, f"已删除角色 {strippedText}")


model_change_cmd = on_command('model_change', priority=5, block=True)

@model_change_cmd.handle()
async def handle_model_change(ctx: Ctx, args: Message = CommandArg()):
    user_id = await ctx.get_user_id(auto_create=True)
    strippedText = args.extract_plain_text().strip()
    
    if strippedText:
        if "deepseek" in strippedText:
            # 所有 deepseek 系（含 deepseek/deepseek-pro/vision 等）统一路由到 deepseek-flash
            newModel = "deepseek-flash"
        elif strippedText == "lzusa" or strippedText.startswith("lzusa ") or strippedText.startswith("lzusa:"):
            if not await permissionCheck(ctx, "model"):
                await send_finish(model_change_cmd, "需要高级模型权限！")
                return
            if strippedText == "lzusa":
                newModel = "lzusa"
            elif strippedText.startswith("lzusa:"):
                newModel = strippedText
            else:
                newModel = f"lzusa:{strippedText[6:].strip()}"
        else:
            newModel = strippedText
            await send_reply(model_change_cmd, "注意，你定义的模型名称不在预设列表，chat可能报错！")
    else:
        newModel = "deepseek-flash"
    
    if not await db.updateUsingModel(user_id, newModel):
        await send_finish(model_change_cmd, "请先使用 !chat 激活大模型对话功能。")
        return
    output = f"已切换到{newModel}模型"
    await send_finish(model_change_cmd, output)


chat_save_cmd = on_command('chat_save', aliases={'save_conversation'}, priority=5, block=True)

@chat_save_cmd.handle()
async def handle_chat_save(ctx: Ctx, args: Message = CommandArg()):
    if not await permissionCheck(ctx, 'chat'):
        return
    user_id = await ctx.get_user_id(auto_create=True)
    strippedArg = args.extract_plain_text().strip()
    history = await readDefaultConversation(user_id)
    fileName = re.sub(r'[\\/:*?"<>|]', '', strippedArg)
    if fileName == "":
        timeStr = time.strftime('%Y%m%d%H%M', time.localtime())
        systemPrompt = history[0] if history and len(history) > 0 and history[0].role == 'system' else None
        roleName = systemPrompt.botRoleName if systemPrompt else ''
        fileName = f"{roleName}_{timeStr}" if roleName else timeStr
    saveConversation(user_id, fileName, history)
    await send_finish(chat_save_cmd, f"已保存当前对话记录，记录名称为 {fileName} ")


chat_load_cmd = on_command('chat_load', aliases={'load_conversation'}, priority=5, block=True)

@chat_load_cmd.handle()
async def handle_chat_load(ctx: Ctx, args: Message = CommandArg()):
    if not await permissionCheck(ctx, 'chat'):
        return
    user_id = await ctx.get_user_id(auto_create=True)
    arg_text = args.extract_plain_text().strip()

    loadableFiles = []
    for file in os.listdir(HISTORY_PATH):
        if file.startswith(f"{user_id}_") and file.endswith(".json"):
            file_path = os.path.join(HISTORY_PATH, file)
            display_name = file[len(f"{user_id}_"):-5]
            mtime = os.path.getmtime(file_path)
            loadableFiles.append((display_name, mtime))
    if not loadableFiles:
        await send_finish(chat_load_cmd, "没有可加载的对话记录。")
        return
    loadableFiles.sort(key=lambda x: x[1], reverse=True)

    loadableFileNames = [file[0] for file in loadableFiles]

    if arg_text.isdigit():
        idx = int(arg_text) - 1
        if 0 <= idx < len(loadableFileNames):
            fileName = loadableFileNames[idx]
            history = readConversation(user_id, fileName)
            if history:
                saveDefaultConversation(user_id, history)
                
                preview = f"已加载对话记录：{fileName}\n\n"
                
                conversation_messages = [msg for msg in history if msg.role != 'system']
                
                if len(conversation_messages) >= 2:
                    preview += "上一轮对话内容：\n"
                    for msg in conversation_messages[-2:]:
                        role_display = "你" if msg.role == 'user' else "AI"
                        content_text = contentToText(msg.content)
                        
                        if len(content_text) > 200:
                            content_text = content_text[:200] + "..."
                        
                        preview += f"{role_display}：{content_text}\n"
                elif len(conversation_messages) == 1:
                    msg = conversation_messages[0]
                    content_text = contentToText(msg.content)
                    
                    if len(content_text) > 200:
                        content_text = content_text[:200] + "..."
                    
                    preview += f"对话内容：{content_text}"
                else:
                    preview += "（对话记录为空）"
                
                await send_finish(chat_load_cmd, preview)
            else:
                await send_finish(chat_load_cmd, f"无法加载对话记录：{fileName}")
        else:
            await send_finish(chat_load_cmd, f"序号无效，请输入 1-{len(loadableFileNames)} 之间的数字")
        return

    selectListStr = "请选择要加载的对话记录(输入序号)：\n"
    for idx, fileName in enumerate(loadableFiles):
        selectListStr += f"{idx + 1}. {fileName}\n"
        if idx >= 9:
            break

    await send_finish(chat_load_cmd, selectListStr + "\n(请使用 !chat_load [序号] 来选择)")


chat_help_cmd = on_command('chat_help', priority=5, block=True)

@chat_help_cmd.handle()
async def handle_chat_help(ctx: Ctx):
    user_id = await ctx.get_user_id(auto_create=True)
    chatUser = await db.getChatUser(user_id)
    if chatUser is None:
        await send_finish(chat_help_cmd, "你尚未激活大模型对话功能。可使用!chat开启一个对话以激活。")
        return

    output = "chat_user: 查看chat权限等相关信息\nchat: 开始一个新对话（可附带文本/图片）"
    output += "\nchatc: 继续上一轮对话\nchatb: 撤回上一轮对话\nchatr: 撤回上一轮对话并重新生成"
    output += "\nchatn: 无视当前角色设定，开始一个新对话"
    output += "\n#chat: 回复一条消息，以被回复内容开始新对话（可在指令后附加文字）"
    output += "\n#chatn: 回复一条消息，以被回复内容开始新对话（使用默认角色，可附加文字）"
    output += "\nchat_save: 手动保存当前对话记录"
    output += "\nchat_load: 加载已保存的对话记录文件"
    if chatUser.allowRole:
        output += ("\nrole_change: 切换当前角色\nrole_detail: 查看角色描述信息\n"
                   "role_update: 新增/更新角色描述信息(-g 设置为全局角色)\nrole_delete: 删除角色")
    output += "\nmodel_change: 切换语言模型（deepseek-flash/lzusa，lzusa 需进阶模型权限）"
    if await is_super_admin(user_id):
        output += "\nchat_user_update: 更改指定人员chat权限(-p私聊 -r角色 -m进阶模型 -v更高上限 -u无限使用)"
    output += "\n\n当前默认使用的模型：deepseek-flash\n对话使用的是收费api，请勿滥用！"
    await send_finish(chat_help_cmd, output)


def contentToText(content) -> str:
    """把消息 content 提取为纯文本（用于预览展示等场景）"""
    if isinstance(content, str):
        return content
    text = ""
    for part in content or []:
        if isinstance(part, TextPart):
            text += part.text
        elif isinstance(part, dict) and 'text' in part:
            text += part['text']
    return text


async def getChatContent(ctx: Ctx, args: Message):
    inputText = args.extract_plain_text()
    imgUrls = ctx.images
    if not inputText and not imgUrls:
        # 裸发无参数无图：Responses API 拒收空消息，用单个空格保持“空白对话”语义
        inputText = ' '
    userContent = [TextPart(text=inputText)]
    for url in imgUrls:
        userContent.append(ImagePart(url=url))
    return userContent


def _buildContent(text: str, imgUrls: list):
    """从纯文本与图片 URL 构造 chat content（text 与图均可能为空）"""
    content = [TextPart(text=text)]
    for url in imgUrls:
        content.append(ImagePart(url=url))
    return content


async def chat(user_id, content, isNewConversation: bool, useDefaultRole=False,
               web_search: bool = False, read_url: bool = False):
    """执行一轮对话

    web_search / read_url 仅 !chat 系指令与 #chat / #chatn 回复触发传 True，
    声明服务端联网工具（模型自判是否使用）；怪话、审核等其它路径保持 False，
    不产生搜索相关 token。
    """
    chatUser = await db.getChatUser(user_id)
    
    model = chatUser.chosenModel
    roleId = 0 if useDefaultRole else chatUser.chosenRoleId
    history = await getNewConversation(user_id, roleId) if isNewConversation else await readDefaultConversation(user_id)
    history.append(ChatMessage(role="user", content=content))

    try:
        result = await getChatReply(model, history, web_search, read_url)
        reply = result.reply
        if not reply or not reply.strip():
            # DeepSeek 服务方故障时，网关会在 ~900s 超时后返回 200 空响应
            # （total=0、finish 为空），等同于模型方长时间未给出回复。
            # 此时静默终止：不发送空回复、不写历史、不计 token，仅记录日志。
            print(f"[chat] 模型返回空响应，chat 已静默终止: user={user_id} model={model} "
                  f"total={result.token_usage} finish={result.finish_reason}")
            return None
        reply = get_sensitive_filter().filter(reply)
        await db.addTokenUsage(chatUser, result.token_usage)
        saveDefaultConversation(user_id, history)

        if isNewConversation:
            role = await db.getChatRoleById(roleId)
            roleName = role.name if role and roleId != 0 else ""
        else:
            systemPrompt = history[0] if history and len(history) > 0 and history[0].role == 'system' else None
            roleName = systemPrompt.botRoleName if systemPrompt else ""
        roleSign = f"\nRole: {roleName}" if roleName else ""
        modelSign = "(Lzusa)" if "lzusa" in model else ""
        tokenSign = f"\nTokens{modelSign}: {result.token_usage}"
        return reply + "\n" + roleSign + tokenSign
    except Exception as e:
        reason = str(e) if str(e) else "Timeout"
        await send_log(f"user: {user_id} 的 {model} api调用出现异常，异常原因为：{reason}")
        print(f"Catch Time: {datetime.datetime.now().timestamp()}")
        return "对话出错了，请稍后再试。"


async def _get_chat_reply_with_image_selfheal(model, history, web_search=False, read_url=False):
    """调用模型；历史图片失效时剔除该图后重试

    DeepSeek 抓不到历史图片会整请求 400（报错含坏图 URL），这里按 URL 剔除后重试，
    让对话忽略过期图片继续。每次至少剔掉一张图，循环必然收敛；剔除结果由 chat()
    成功存档时落盘，一次修复永久生效。
    """
    dropped = 0
    while True:
        try:
            return await ChatService.get_chat_reply(
                model, history, reasoning_effort="none", source="chat",
                web_search=web_search, read_url=read_url, max_output_tokens=2048)
        except BadRequestError as e:
            url = ChatService.parse_expired_image_url(e)
            if not url or not ChatService.drop_image_parts(history, url):
                raise
            dropped += 1
            print(f"[chat-selfheal] 历史图片已失效，剔除后重试: url={url} 累计剔除={dropped}")


async def getChatReply(model, history, web_search=False, read_url=False):
    """调用大模型并返回 ChatReply

    空回复（模型方长时间未给出回复后的空响应）不写入 history，
    由调用方 chat() 静默终止，避免空 assistant 消息污染后续对话上下文。
    """
    startTimeStamp = datetime.datetime.now().timestamp()
    print(f"Start Time: {startTimeStamp}")
    result = await _get_chat_reply_with_image_selfheal(model, history, web_search, read_url)
    endTimeStamp = datetime.datetime.now().timestamp()
    print(f"Response Time: {endTimeStamp}, Used Time: {endTimeStamp - startTimeStamp}")
    print(f"Response: {result.reply}")
    if result.reply:
        history.append(ChatMessage(role="assistant", content=result.reply))
    else:
        print(f"Empty Response: total={result.token_usage} finish={result.finish_reason}")
    if "deepseek" in model and result.reasoning_text:
        print(f"Reasoning Content:{result.reasoning_text}")
    finishReason = result.finish_reason
    if finishReason != "stop":
        print(f"Finish Reason: {finishReason}")
    return result


async def undo(user_id):
    history = await readDefaultConversation(user_id)
    if len(history) < 2:
        return None
    history.pop()
    latestWord = history.pop()
    saveDefaultConversation(user_id, history)
    return latestWord


async def getNewConversation(user_id, roleId):
    history = await readDefaultConversation(user_id, forceToGetResult=False)
    if history and len(history) > 0:
        saveConversation(user_id, '[上个对话自动存档]', history)
    role = await db.getChatRoleById(roleId)
    if not role:
        return []
    if roleId == 0:
        if not role.detail:
            return []
        return [ChatMessage(role="system", content=[TextPart(text=role.detail)])]
    return [ChatMessage(role="system", botRoleName=role.name, content=[TextPart(text=role.detail)])]


async def readDefaultConversation(user_id, forceToGetResult=True):
    result = readConversation(user_id, None)
    if result is None and forceToGetResult:
        chatUser = await db.getChatUser(user_id)
        return await getNewConversation(user_id, chatUser.chosenRoleId)
    return result


def saveDefaultConversation(user_id, history):
    saveConversation(user_id, None, history)


def readConversation(user_id, fileName):
    fullFileName = f"{user_id}_{fileName}" if fileName else f"{user_id}"
    savePath = HISTORY_PATH + fullFileName + ".json"
    if not os.path.exists(savePath):
        return None
    with open(savePath, encoding="utf-8") as f:
        return [ChatMessage.from_dict(msg) for msg in json.load(f)]


def saveConversation(user_id, fileName, history):
    fullFileName = f"{user_id}_{fileName}" if fileName else f"{user_id}"
    savePath = HISTORY_PATH + fullFileName + ".json"
    with open(savePath, "w", encoding="utf-8") as f:
        json.dump([msg.to_dict() for msg in history], f, ensure_ascii=False, indent=4)


async def permissionCheck(ctx: PlatformContext, checker: str):
    user_id = await ctx.get_user_id(auto_create=True)
    
    if checker == 'admin':
        return await is_super_admin(user_id)

    chatUser = await db.getChatUser(user_id)
    
    if chatUser is None:
        await db.updateChatUser(user_id, '')
        chatUser = await db.getChatUser(user_id)

    if checker == 'chat':
        if 0 < chatUser.dailyTokenLimit <= chatUser.todayTokenUse:
            return False
        if not ctx.is_group:
            return chatUser.allowPrivate
        return True
    if checker == 'role':
        return chatUser.allowRole
    if checker == 'model':
        return chatUser.allowAdvancedModel
    return False


if scheduler:
    @scheduler.scheduled_job('cron', hour=3, minute=1, misfire_grace_time=None)
    async def resetTodayTokenUseRunner():
        await db.resetTodayTokenUse()
        print("已重置所有用户的todayTokenUse")
