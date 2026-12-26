"""
仓库服务模块

包含所有与仓库、用户相关的业务逻辑
"""

import sys
import os
from typing import Dict, Any, List


import core.db.kusa_system as baseDB
import core.db.kusa_item as itemDB
import core.db.user as user_db
from core.db.models import UnifiedUser
from core.services.transaction import BizError, transactional


VIP_TITLE_NAMES = [
    '用户', '信息员', '高级信息员', '特级信息员', '后浪信息员',
    '天琴信息员', '天琴信息节点', '天琴信息矩阵', '天琴信息网络',
    '???', '???', '???', '???'
]

# 用户显示名上限。按 Unicode 码点计数，与前端 Array.from(name).length 保持一致。
USER_NAME_MAX_LENGTH = 18


class WarehouseService:
    """仓库服务类"""
    
    @staticmethod
    async def get_warehouse_info(userId: int) -> Dict[str, Any]:
        """获取仓库完整信息"""
        user = await baseDB.getKusaUser(userId)
        if not user:
            return {'error': '用户不存在'}

        unified_user = await user_db.getUnifiedUser(userId)
        real_qq = unified_user.realQQ if unified_user else None
        
        result = {
            'user': {
                'qq': real_qq,
                'userId': userId,
                'name': user.name,
                'title': user.title,
                'vipLevel': user.vipLevel,
                'kusa': user.kusa,
                'advKusa': user.advKusa
            },
            'items': []
        }
        
        items_wealth = await itemDB.getItemsByType("财产")
        for item in items_wealth:
            amount = await itemDB.getItemAmount(userId, item.name)
            if amount != 0:
                storage = await itemDB.getItemStorageInfo(userId, item.name)
                result['items'].append({
                    'item': {
                        'name': item.name,
                        'type': '财产',
                        'detail': item.detail,
                        'isControllable': item.isControllable,
                        'isTransferable': item.isTransferable,
                        'amountLimit': item.amountLimit
                    },
                    'amount': amount,
                    'allowUse': storage.allowUse if storage else True
                })
        
        items_g = await itemDB.getItemsByType("G")
        for item in items_g:
            amount = await itemDB.getItemAmount(userId, item.name)
            if amount != 0:
                storage = await itemDB.getItemStorageInfo(userId, item.name)
                result['items'].append({
                    'item': {
                        'name': item.name,
                        'type': 'G',
                        'detail': item.detail,
                        'isControllable': item.isControllable,
                        'isTransferable': item.isTransferable,
                        'amountLimit': item.amountLimit
                    },
                    'amount': amount,
                    'allowUse': storage.allowUse if storage else True
                })
        
        items_title = await itemDB.getItemsByType("称号")
        for item in items_title:
            amount = await itemDB.getItemAmount(userId, item.name)
            if amount != 0:
                storage = await itemDB.getItemStorageInfo(userId, item.name)
                result['items'].append({
                    'item': {
                        'name': item.name,
                        'type': '称号',
                        'detail': item.detail,
                        'isControllable': item.isControllable,
                        'isTransferable': item.isTransferable,
                        'amountLimit': item.amountLimit
                    },
                    'amount': amount,
                    'allowUse': storage.allowUse if storage else True
                })
        
        items_blueprint = await itemDB.getItemsByType("图纸")
        for item in items_blueprint:
            amount = await itemDB.getItemAmount(userId, item.name)
            if amount != 0:
                storage = await itemDB.getItemStorageInfo(userId, item.name)
                result['items'].append({
                    'item': {
                        'name': item.name,
                        'type': '图纸',
                        'detail': item.detail,
                        'isControllable': item.isControllable,
                        'isTransferable': item.isTransferable,
                        'amountLimit': item.amountLimit
                    },
                    'amount': amount,
                    'allowUse': storage.allowUse if storage else True
                })
        
        items_ability = await itemDB.getItemsByType("能力")
        for item in items_ability:
            amount = await itemDB.getItemAmount(userId, item.name)
            if amount != 0:
                storage = await itemDB.getItemStorageInfo(userId, item.name)
                result['items'].append({
                    'item': {
                        'name': item.name,
                        'type': '能力',
                        'detail': item.detail,
                        'isControllable': item.isControllable,
                        'isTransferable': item.isTransferable,
                        'amountLimit': item.amountLimit
                    },
                    'amount': amount,
                    'allowUse': storage.allowUse if storage else True
                })
        
        items_useable = await itemDB.getItemsByType("道具")
        for item in items_useable:
            amount = await itemDB.getItemAmount(userId, item.name)
            if amount != 0:
                storage = await itemDB.getItemStorageInfo(userId, item.name)
                result['items'].append({
                    'item': {
                        'name': item.name,
                        'type': '道具',
                        'detail': item.detail,
                        'isControllable': item.isControllable,
                        'isTransferable': item.isTransferable,
                        'amountLimit': item.amountLimit
                    },
                    'amount': amount,
                    'allowUse': storage.allowUse if storage else True
                })
        
        return result
    
    @staticmethod
    async def get_item_detail(userId: int, item_name: str) -> Dict[str, Any]:
        """获取物品详情"""
        item = await itemDB.getItem(item_name)
        if not item:
            return {'error': 'ITEM_NOT_FOUND'}
        
        storage = await itemDB.getItemStorageInfo(userId, item_name)
        
        return {
            'item': {
                'name': item.name,
                'type': item.type,
                'shopPrice': item.shopPrice,
                'sellingPrice': item.sellingPrice,
                'isTransferable': item.isTransferable,
                'isControllable': item.isControllable,
                'amountLimit': item.amountLimit,
                'detail': item.detail
            },
            'owned': {
                'amount': storage.amount if storage else 0,
                'allowUse': storage.allowUse if storage else True
            }
        }
    
    @staticmethod
    @transactional
    async def compress_kusa(userId: int, adv_amount: int) -> Dict[str, Any]:
        """草压缩"""
        base_exist = await itemDB.getItemAmount(userId, '草压缩基地')
        if not base_exist:
            return {'success': False, 'error': 'NO_BASE', 'message': '没有草压缩基地'}
        
        adv_amount = abs(adv_amount)
        kusa_use = 1000000 * adv_amount
        
        if not await baseDB.deductKusa(userId, kusa_use):
            return {
                'success': False,
                'error': 'INSUFFICIENT_KUSA',
                'message': f'需要{kusa_use}草来压缩'
            }
        
        await baseDB.changeAdvKusa(userId, adv_amount)
        
        await baseDB.setTradeRecord(
            userId=userId, tradeType='草压缩',
            gainItemName='草之精华', gainItemAmount=adv_amount,
            costItemName='草', costItemAmount=kusa_use
        )
        
        return {
            'success': True,
            'message': f'压缩成功！消耗{kusa_use}草，产出{adv_amount}草之精华',
            'advKusaGained': adv_amount,
            'kusaUsed': kusa_use
        }
    
    @staticmethod
    async def transfer_kusa(userId: int, target_userId: int, amount: int) -> Dict[str, Any]:
        """草转让
        
        Args:
            userId: 转让者用户ID
            target_userId: 接收者用户ID
            amount: 转让数量
            
        Returns:
            Dict: 包含 success, message, error 等字段的结果
        """
        target_user = await user_db.getUnifiedUser(target_userId)
        if not target_user:
            return {'success': False, 'error': 'TARGET_NOT_FOUND', 'message': '目标用户不存在'}

        # 不能转让给自己
        if userId == target_userId:
            return {'success': False, 'error': 'SELF_TRANSFER', 'message': '不能转让给自己'}

        # 检查转让者草是否足够，扣减与入账在同一事务内完成
        # 注意：事务块内不能直接 return（会走 commit 而非回滚），失败须抛 BizError 触发回滚
        from tortoise.transactions import in_transaction
        try:
            async with in_transaction():
                if not await baseDB.deductKusa(userId, amount):
                    raise BizError('INSUFFICIENT_KUSA', '草不足')

                if not await baseDB.changeKusa(target_userId, amount):
                    # 目标用户没有生草账户（KusaBase 行不存在），扣减须回滚
                    raise BizError('TARGET_NOT_FOUND', '对方没有生草账户')

                # 记录转让（同时记录双方，供收款方在 Web 端查询确认）
                # 不再写入 TradeRecord：TradeRecord 仅记录发起方的物品/草收付用于统计，转让改由 TransferRecord 承载
                await baseDB.setTransferRecord(
                    fromUserId=userId,
                    toUserId=target_userId,
                    tradeType='草',
                    itemName=None,
                    amount=amount
                )
        except BizError as exc:
            return {'success': False, 'error': exc.code, 'message': exc.message, 'errorMsg': exc.message}
        
        return {
            'success': True,
            'message': '转让成功',
            'fromUserId': userId,
            'toUserId': target_userId,
            'amount': amount
        }

    @staticmethod
    async def get_transfer_target_by_qq(real_qq: str) -> UnifiedUser:
        """通过QQ号获取转让目标用户

        Args:
            real_qq: QQ号

        Returns:
            UnifiedUser 或 None
        """
        return await user_db.getUnifiedUserByRealQQ(real_qq)

    @staticmethod
    async def get_transfer_target_by_id(user_id: int) -> UnifiedUser:
        """通过用户ID获取转让目标用户

        Args:
            user_id: 用户ID

        Returns:
            UnifiedUser 或 None
        """
        return await user_db.getUnifiedUser(user_id)

    @staticmethod
    async def get_transfer_records(
        userId: int,
        direction: str = 'all',
        tradeType: str = 'all',
        page: int = 1,
        pageSize: int = 10
    ) -> Dict[str, Any]:
        """查询本人相关的转让记录（转出与转入）

        Args:
            userId: 查询者用户ID
            direction: 'in' 仅收到 / 'out' 仅转出 / 'all' 全部
            tradeType: '草' / '物品' / 'all'
            page: 页码，从 1 开始
            pageSize: 每页条数

        Returns:
            Dict: {'records': [...], 'total': int, 'page': int, 'pageSize': int}
            每条记录含 fromUserId/toUserId/counterpartyId/counterpartyQq/isIncoming 等字段
        """
        # 方向决定按接收方还是转出方过滤；'all' 时同时匹配两者
        fromUserId = userId if direction == 'out' else None
        toUserId = userId if direction == 'in' else None

        type_filter = tradeType if tradeType in ('草', '物品') else None

        total = await baseDB.countTransferRecords(
            userId=userId if direction == 'all' else None,
            fromUserId=fromUserId,
            toUserId=toUserId,
            tradeType=type_filter
        )

        page = max(1, page)
        pageSize = max(1, pageSize)
        records = await baseDB.getTransferRecords(
            userId=userId if direction == 'all' else None,
            fromUserId=fromUserId,
            toUserId=toUserId,
            tradeType=type_filter,
            limit=pageSize,
            offset=(page - 1) * pageSize
        )

        # 只取当前页涉及的对方ID，批量补齐QQ号，避免逐条查询
        counterparty_ids = []
        for record in records:
            counterparty_id = record.toUser_id if record.fromUser_id == userId else record.fromUser_id
            if counterparty_id is not None and counterparty_id not in counterparty_ids:
                counterparty_ids.append(counterparty_id)
        qq_map = await user_db.getRealQQsByUserIds(counterparty_ids)

        items = []
        for record in records:
            is_incoming = record.toUser_id == userId
            counterparty_id = record.fromUser_id if is_incoming else record.toUser_id
            items.append({
                'timestamp': int(record.timestamp),
                'tradeType': record.tradeType,
                'itemName': record.itemName,
                'amount': record.amount,
                'isIncoming': is_incoming,
                'fromUserId': record.fromUser_id,
                'toUserId': record.toUser_id,
                'counterpartyId': counterparty_id,
                'counterpartyQq': qq_map.get(counterparty_id) if counterparty_id is not None else None
            })

        return {
            'records': items,
            'total': total,
            'page': page,
            'pageSize': pageSize
        }

    @staticmethod
    async def change_name(userId: int, name: str) -> Dict[str, Any]:
        """改名：去除首尾空白后，最多 18 个 Unicode 码点。"""
        if not isinstance(name, str):
            return {'success': False, 'error': 'INVALID_NAME', 'message': '名字必须是文本'}

        normalized_name = name.strip()
        if not normalized_name:
            return {'success': False, 'error': 'EMPTY_NAME', 'message': '名字不能为空'}
        if len(normalized_name) > USER_NAME_MAX_LENGTH:
            return {
                'success': False,
                'error': 'NAME_TOO_LONG',
                'message': f'名字最多{USER_NAME_MAX_LENGTH}个字'
            }

        success = await baseDB.changeKusaUserName(userId, normalized_name)
        if success:
            return {'success': True, 'message': f'名字已改为{normalized_name}', 'name': normalized_name}
        return {'success': False, 'error': 'FAILED', 'message': '改名失败'}
    
    @staticmethod
    async def change_title(userId: int, title: str = None) -> Dict[str, Any]:
        """修改称号"""
        success = await baseDB.changeKusaUserTitle(userId, title)
        if success:
            return {'success': True, 'message': f'称号已修改为{title if title else "无"}'}
        return {'success': False, 'error': 'FAILED'}

    @staticmethod
    async def get_items_by_type(item_type: str, userId: int = None) -> List[Dict[str, Any]]:
        """获取指定类型物品列表"""
        items = await itemDB.getItemsByType(item_type)
        
        if userId:
            user_items = []
            for item in items:
                amount = await itemDB.getItemAmount(userId, item.name)
                if amount > 0:
                    user_items.append({
                        'name': item.name,
                        'type': item.type,
                        'detail': item.detail,
                        'shopPrice': item.shopPrice
                    })
            return user_items
        else:
            return [
                {
                    'name': item.name,
                    'type': item.type,
                    'detail': item.detail,
                    'shopPrice': item.shopPrice
                }
                for item in items
            ]
    
    @staticmethod
    @transactional
    async def upgrade_vip(userId: int) -> Dict[str, Any]:
        """VIP升级"""
        user = await baseDB.getKusaUser(userId)
        if not user:
            return {'success': False, 'error': 'USER_NOT_FOUND', 'message': '用户不存在'}

        currentLevel = user.vipLevel
        if currentLevel >= 4:
            return {
                'success': False,
                'error': 'VIP_LEVEL_EXCEEDED',
                'message': '你已经是后浪信息员了，不能使用本指令提升信息员等级！如果需要进一步升级，请使用"!进阶信息员升级"。'
            }

        newLevel = currentLevel + 1
        costKusa = 50 * (10 ** newLevel)

        if not await baseDB.upgradeVipIfCurrent(userId, currentLevel, costKusa):
            latest = await baseDB.getKusaUser(userId)
            if latest and latest.vipLevel != currentLevel:
                return {'success': False, 'error': 'VIP_UPGRADE_CONFLICT', 'message': '升级失败，请重试'}
            return {
                'success': False,
                'error': 'INSUFFICIENT_KUSA',
                'message': f'成为{VIP_TITLE_NAMES[newLevel]}需要消耗{costKusa}草，你的草不足'
            }

        await baseDB.setTradeRecord(
            userId=userId,
            tradeType='信息员升级',
            gainItemName=f'VIP等级{newLevel}',
            gainItemAmount=1,
            costItemName='草',
            costItemAmount=costKusa
        )
        
        return {
            'success': True,
            'message': f'升级成功！当前等级: Lv{newLevel}',
            'newLevel': newLevel,
            'costKusa': costKusa
        }
    
    @staticmethod
    @transactional
    async def advanced_upgrade_vip(userId: int) -> Dict[str, Any]:
        """VIP进阶升级"""
        user = await baseDB.getKusaUser(userId)
        if not user:
            return {'success': False, 'error': 'USER_NOT_FOUND', 'message': '用户不存在'}

        currentLevel = user.vipLevel
        if currentLevel < 4:
            return {
                'success': False,
                'error': 'VIP_LEVEL_NOT_ENOUGH',
                'message': '你还不是后浪信息员，不能使用本指令提升信息员等级！如果需要升级，请使用"!信息员升级"。'
            }

        if currentLevel >= 8:
            return {'success': False, 'error': 'VIP_MAX_LEVEL', 'message': '你已经是当前最高级的信息员了！'}

        newLevel = currentLevel + 1
        costAdvPoint = 10 ** (newLevel - 4)

        if not await baseDB.upgradeVipIfCurrent(userId, currentLevel, costAdvPoint, type='advKusa'):
            latest = await baseDB.getKusaUser(userId)
            if latest and latest.vipLevel != currentLevel:
                return {'success': False, 'error': 'VIP_UPGRADE_CONFLICT', 'message': '升级失败，请重试'}
            return {
                'success': False,
                'error': 'INSUFFICIENT_ADV_KUSA',
                'message': f'成为{VIP_TITLE_NAMES[newLevel]}需要消耗{costAdvPoint}个草之精华，你的草之精华不足'
            }

        await baseDB.setTradeRecord(
            userId=userId,
            tradeType='进阶信息员升级',
            gainItemName=f'VIP等级{newLevel}',
            gainItemAmount=1,
            costItemName='草之精华',
            costItemAmount=costAdvPoint
        )
        
        return {
            'success': True,
            'message': f'进阶成功！当前等级: Lv{newLevel}',
            'newLevel': newLevel,
            'costAdvPoint': costAdvPoint
        }
