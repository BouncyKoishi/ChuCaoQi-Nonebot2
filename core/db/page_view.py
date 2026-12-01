"""页面访问统计数据库访问模块"""

import datetime
from typing import List, Optional

from .models import PageView


async def createPageView(userId: Optional[int], path: str, pageName: Optional[str] = None) -> None:
    """记录一次页面访问"""
    await PageView.create(userId=userId, path=path, pageName=pageName)


async def getPageViewsSince(startTime: datetime.datetime) -> List[PageView]:
    """获取指定时间之后的页面访问记录"""
    return await PageView.filter(createdAt__gte=startTime)
