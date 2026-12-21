import typing
import httpx
from datetime import datetime
from nonebot import on_command
from nonebot.adapters import Bot, Event
from nonebot.log import logger
from nonebot_plugin_apscheduler import scheduler
from kusa_base import plugin_config, send_group_msg
from multi_platform import send_finish


NETWORK_REPORT_URL = 'https://i.akarin.dev/sysu-network-report.json'
REQUEST_TIMEOUT = 20.0


class SysuNetworkReport(typing.NamedTuple):
    title: str
    time: datetime
    content: str

    def __str__(self) -> str:
        return '\n'.join((
            self.title,
            self.time.strftime('%Y-%m-%d %H:%M'),
            '=' * 24,
            self.content,
        ))


latestReport: typing.Optional[SysuNetworkReport] = None
ENV_PROD = (plugin_config.get('env', 'dev') == 'prod')


async def fetch_sysu_network_reports() -> typing.List[SysuNetworkReport]:
    """从 i.akarin.dev 拉取校园网公告列表。

    i.akarin.dev 由 Cloudflare 防护：经本机 Mihomo 代理（bot 服务注入的
    http_proxy/https_proxy）出口访问会被拦成 403 挑战页，服务器直连则正常。
    因此这里固定 trust_env=False，不读取环境变量里的代理配置。
    """
    async with httpx.AsyncClient(timeout=REQUEST_TIMEOUT, trust_env=False) as client:
        response = await client.get(NETWORK_REPORT_URL)
        response.raise_for_status()
        return [
            SysuNetworkReport(
                title=item['title'],
                time=datetime.fromisoformat(item['time']),
                content=item['content'],
            )
            for item in response.json()
        ]


if scheduler:
    @scheduler.scheduled_job('cron', hour='8-23', minute='0', second='5', misfire_grace_time=120)
    async def getNetworkReportRunner():
        global latestReport
        if not ENV_PROD:
            return

        try:
            reports = await fetch_sysu_network_reports()
            newest_report = max(reports, key=lambda x: x.time)

            if latestReport is not None:
                for x in filter(lambda x: x.time > latestReport.time, reports):
                    await send_group_msg_to_sysu(str(x))
            latestReport = newest_report
            logger.info(f'校园网公告获取成功，共{len(reports)}条，最新：{newest_report.title}')
        except Exception as e:
            logger.error(f'获取校园网公告失败: {e!r}')


    @scheduler.scheduled_job('cron', minute='0', hour='20', day='1-31/4', month='1,7', second='5', misfire_grace_time=120)
    async def vacationMentionRunner():
        if not ENV_PROD:
            return
        await send_group_msg_to_sysu('给网费按个暂停键！\n寒暑假将至，可以前往 https://netpay.sysu.edu.cn/ 自助办理个人网络服务的暂停和恢复。')


async def send_group_msg_to_sysu(message: str):
    sysu_group = plugin_config.get('group', {}).get('sysu')
    if not sysu_group:
        return
    ok = await send_group_msg(sysu_group, message)
    if not ok:
        print(f'校园网公告推送群{sysu_group}失败')


校园网_cmd = on_command('校园网', priority=5, block=True)


@校园网_cmd.handle()
async def handle_校园网():
    if not ENV_PROD:
        await send_finish(校园网_cmd, '校园网公告同步功能在测试环境未开启。')
        return

    # 指令按需实时拉取，避免进程刚重启、定时任务尚未跑过时误报“暂无公告”；
    # 拉取失败时回落到定时任务最近一次成功获取的缓存
    try:
        reports = await fetch_sysu_network_reports()
    except Exception as e:
        logger.error(f'获取校园网公告失败: {e!r}')
        if latestReport is None:
            await send_finish(校园网_cmd, '获取校园网公告失败，请稍后重试。')
            return
        await send_finish(校园网_cmd, f'获取校园网公告失败，以下为上次获取的公告：\n{latestReport}')
        return

    if not reports:
        await send_finish(校园网_cmd, '暂无校园网公告信息。')
        return
    report = max(reports, key=lambda x: x.time)
    await send_finish(校园网_cmd, str(report))
