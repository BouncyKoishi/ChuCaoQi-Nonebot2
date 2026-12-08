"""
生草服务模块

包含所有与生草、农田相关的业务逻辑
"""

import sys
import os
import re
import random
import math
from typing import Dict, Any, List, Optional
from datetime import datetime, timedelta


import core.db.kusa_system as baseDB
import core.db.kusa_field as fieldDB
import core.db.kusa_item as itemDB
import core.db.user as user_db

from core.utils import intToRomanNum
from core.services.transaction import BizError, transactional


def _get_chain_length_str(chain_str: str):
    """获取连号长度字符串"""
    chain_length = len(chain_str)
    return "零一二三四五六七八九十"[chain_length] + "连" if chain_length <= 10 else f"{chain_length}连"


def _get_chain_bonus_amount(chain_str: str):
    """获取连号奖励数量"""
    chain_number = int(chain_str[0])
    chain_length = len(chain_str)
    return int(((chain_number + 1) // 3 + 1) * (3 ** (chain_length - 2)))


ADV_KUSA_PROBABILITY_DICT = {0: 0, 1: 0.125, 2: 0.5, 3: 0.5, 4: 0.625}
KUSA_TYPE_EFFECT_MAP = {
    '巨草': 2, '巨巨草': 3, '巨灵草': 4, '速草': 0.75, '速速草': 0.5,
    '灵草': 2, '不灵草': 0, '灵草II': 3, '灵草III': 4, '灵草IV': 5,
    '灵草V': 6, '灵草VI': 7, '灵草VII': 8, '灵草VIII': 9, '神灵草': 10
}
ADV_KUSA_TYPE_EFFECT_MAP = {
    '巨草': 2, '巨巨草': 3, '巨灵草': 4, '灵草': 2, '灵草II': 3,
    '灵草III': 4, '灵草IV': 5, '灵草V': 6, '灵草VI': 7, '灵草VII': 8,
    '灵草VIII': 9, '神灵草': 10
}
KUSA_TYPE_TIME_MULTIPLIER_MAP = {'巨草': 2, '巨灵草': 2, '巨巨草': 4, '速草': 0.5}
PLANT_COSTING_MAP = {'巨草': 2, '巨灵草': 2, '巨巨草': 4}
KUSA_TECH_LEVEL_EFFECT_DICT = {0: 1, 1: 2.5, 2: 4, 3: 6, 4: 8.4}


class FarmService:
    """生草服务类"""
    
    @staticmethod
    async def get_status(userId: int) -> Dict[str, Any]:
        """获取农田状态"""
        user = await baseDB.getKusaUser(userId)
        if not user:
            await baseDB.createKusaUser(userId)
            user = await baseDB.getKusaUser(userId)
        
        unified_user = await user_db.getUnifiedUser(userId)
        real_qq = unified_user.realQQ if unified_user else None
        
        field = await fieldDB.getKusaField(userId)
        if not field:
            from core.db.models import KusaField
            unified_user = await user_db.getUnifiedUser(userId)
            field = await KusaField.create(
                user=unified_user,
                soilCapacity=25,
                defaultKusaType="草"
            )
        field_amount = await itemDB.getItemAmount(userId, '草地')
        double_magic = await itemDB.getItemAmount(userId, '双生法术卷轴')
        spiritual_sign = await itemDB.getItemAmount(userId, '灵性标记')
        biogas_storage = await itemDB.getItemStorageInfo(userId, '沼气池')
        black_tea = await itemDB.getItemStorageInfo(userId, '红茶')
        fallow_sign = await itemDB.getItemAmount(userId, '休耕标记')
        kela_storage = await itemDB.getItemStorageInfo(userId, '金坷垃')
        weeder_amount = await itemDB.getItemAmount(userId, '除草机')
        mirror_plugin = await itemDB.getItemStorageInfo(userId, '镜中草基因模块')
        spare_capacity = await itemDB.getItemAmount(userId, '后备承载力')
        kusa_quality_level = await itemDB.getTechLevel(userId, '生草质量')
        kusa_tech_level = await itemDB.getTechLevel(userId, '生草数量')
        kusa_tech_effect = KUSA_TECH_LEVEL_EFFECT_DICT.get(kusa_tech_level, 1)
        soil_effect = 1 - 0.1 * (10 - field.soilCapacity) if field.soilCapacity <= 10 else 1
        
        divine_plugin = await itemDB.getItemStorageInfo(userId, '神灵草基因模块')
        spiritless_divine_plugin = await itemDB.getItemStorageInfo(userId, '不灵草灵生模块')
        must_grow = await itemDB.getItemAmount(userId, '生草控制论')
        chain_magic = await itemDB.getItemAmount(userId, '纯酱的生草魔法')
        overload_magic = await itemDB.getItemAmount(userId, '奈奈的过载魔法')
        spiritual_machine = await itemDB.getItemStorageInfo(userId, '灵性自动分配装置')
        
        vip_bonus = 0.5 * (2 ** (user.vipLevel - 1)) if user and user.vipLevel > 0 else 0
        
        result = {
            'userId': userId,
            'qq': real_qq,
            'kusaType': field.kusaType,
            'soilCapacity': field.soilCapacity,
            'defaultKusaType': field.defaultKusaType,
            'isGrowing': bool(field.kusaFinishTs),
            'fieldAmount': field_amount,
            'vipLevel': user.vipLevel if user else 0,
            'vipBonus': vip_bonus,
            'kelaAvailable': kela_storage is not None and kela_storage.allowUse and kela_storage.amount >= field_amount if kela_storage else False,
            'kelaAmount': kela_storage.amount if kela_storage else 0,
            'doubleMagic': double_magic > 0,
            'spiritualSign': spiritual_sign > 0,
            'spiritualSignEffective': spiritual_sign > 0,
            'biogasAvailable': biogas_storage is not None and biogas_storage.allowUse and field.kusaType != '不灵草' if biogas_storage else False,
            'biogasPoolAvailable': biogas_storage is not None and biogas_storage.allowUse if biogas_storage else False,
            'hasBlackTea': black_tea is not None and black_tea.allowUse if black_tea else False,
            'biogasEffect': field.biogasEffect if hasattr(field, 'biogasEffect') else 1,
            'fallowSign': fallow_sign,
            'hasWeeder': weeder_amount > 0,
            'mirrorPluginAvailable': mirror_plugin is not None and mirror_plugin.allowUse and spare_capacity > 0,
            'kusaQualityLevel': kusa_quality_level,
            'kusaQualityEffect': 1 + kusa_quality_level * 0.2 if kusa_quality_level > 0 else 1,
            'kusaTechLevel': kusa_tech_level,
            'kusaTechEffect': kusa_tech_effect,
            'soilEffect': soil_effect,
            'isUsingKela': field.isUsingKela if hasattr(field, 'isUsingKela') else False,
            'isMirroring': field.isMirroring if hasattr(field, 'isMirroring') else False,
            'kusaTypeEffect': KUSA_TYPE_EFFECT_MAP.get(field.kusaType, 1) if field.kusaType else 1,
            'advKusaTypeEffect': ADV_KUSA_TYPE_EFFECT_MAP.get(field.kusaType, 1) if field.kusaType else 1,
            'spareCapacity': spare_capacity,
            'isOverloaded': False,
            'growInfo': None,
            'divinePluginAvailable': divine_plugin is not None and divine_plugin.allowUse,
            'spiritlessDivinePluginAvailable': spiritless_divine_plugin is not None and spiritless_divine_plugin.allowUse,
            'mustGrow': must_grow > 0,
            'chainMagic': chain_magic > 0,
            'overloadMagic': overload_magic > 0,
            'spiritualMachineAvailable': spiritual_machine is not None and spiritual_machine.allowUse,
        }
        
        if field.kusaFinishTs:
            predict_time = datetime.fromtimestamp(field.kusaFinishTs) + timedelta(minutes=1)
            rest_time = predict_time - datetime.now()
            
            result['growInfo'] = {
                'finishTimestamp': field.kusaFinishTs,
                'predictFinishTime': predict_time.isoformat(),
                'remainingSeconds': max(0, rest_time.total_seconds()),
                'kusaResult': field.kusaResult,
                'advKusaResult': field.advKusaResult,
                'isPrescient': field.isPrescient
            }
        
        overload = await itemDB.getItemStorageInfo(userId, '过载标记')
        result['isOverloaded'] = overload is not None
        if overload:
            result['overloadEndTime'] = datetime.fromtimestamp(overload.timeLimitTs).isoformat()
        
        min_predict, max_predict = await FarmService.get_predict(field)
        result['predictKusaMin'] = min_predict
        result['predictKusaMax'] = max_predict
        
        if field.kusaFinishTs and field.isPrescient:
            result['predictAdvKusa'] = field.advKusaResult or 0
        else:
            result['predictAdvKusa'] = 0
        
        result['calculationDetails'] = {
            'baseKusa': '0 ~ 10',
            'vipBonus': vip_bonus,
            'fieldAmount': field_amount,
            'doubleMagic': double_magic > 0,
            'spiritualSign': spiritual_sign > 0,
            'kusaTechEffect': kusa_tech_effect,
            'soilEffect': soil_effect,
            'kusaTypeEffect': KUSA_TYPE_EFFECT_MAP.get(field.kusaType, 1) if field.kusaType else 1,
            'isUsingKela': field.isUsingKela if hasattr(field, 'isUsingKela') else False,
            'isMirroring': field.isMirroring if hasattr(field, 'isMirroring') else False,
            'biogasEffect': field.biogasEffect if hasattr(field, 'biogasEffect') else 1,
            'fallowSign': fallow_sign
        }
        
        return result
    
    @staticmethod
    def _is_capacity_blocked(cap: int, soil_saver_on: bool) -> bool:
        """判断当前承载力是否已不允许生草（跟随土壤保护装置配置）"""
        return (soil_saver_on and cap <= 10) or (not soil_saver_on and cap <= 0)
    
    @staticmethod
    async def _validate_plant_conditions(userId: int, overload: bool = False):
        """生草前置校验：获取/创建田地，并检查生长中、过载、承载力。
        
        返回 (field, soil_saver_on, error)。error 为 None 表示可生草。
        """
        field = await fieldDB.getKusaField(userId)
        
        if not field:
            from core.db.models import KusaField
            unified_user = await user_db.getUnifiedUser(userId)
            field = await KusaField.create(
                user=unified_user,
                soilCapacity=25,
                defaultKusaType="草"
            )

        if field.kusaFinishTs:
            predict_time = datetime.fromtimestamp(field.kusaFinishTs) + timedelta(minutes=1)
            rest_time = predict_time - datetime.now()
            
            if rest_time.total_seconds() > 60:
                return None, False, {
                    'success': False,
                    'error': 'ALREADY_GROWING',
                    'errorMsg': f'你的{field.kusaType}还在生。剩余时间：{int(rest_time.total_seconds() // 60)}min',
                    'data': {
                        'remainingSeconds': rest_time.total_seconds(),
                        'predictFinishTime': predict_time.isoformat()
                    }
                }
            else:
                return None, False, {
                    'success': False,
                    'error': 'ALMOST_DONE',
                    'errorMsg': f'你的{field.kusaType}将在一分钟内长成！'
                }
        
        current_overload = await itemDB.getItemStorageInfo(userId, '过载标记')
        if current_overload:
            overload_end_time = datetime.fromtimestamp(current_overload.timeLimitTs).strftime('%H:%M')
            return None, False, {
                'success': False,
                'error': 'OVERLOADED',
                'errorMsg': f'土地过载中，无法生草！过载结束时间：{overload_end_time}'
            }
        
        if overload:
            overload_magic = await itemDB.getItemAmount(userId, '奈奈的过载魔法')
            if not overload_magic:
                return None, False, {
                    'success': False,
                    'error': 'NO_OVERLOAD_MAGIC',
                    'errorMsg': '你未学会过载魔法，无法进行过载生草'
                }
        
        soil_saver = await itemDB.getItemStorageInfo(userId, '土壤保护装置')
        soil_saver_on = bool(soil_saver and soil_saver.allowUse)
        if FarmService._is_capacity_blocked(field.soilCapacity, soil_saver_on):
            if soil_saver_on:
                return None, soil_saver_on, {
                    'success': False,
                    'error': 'SOIL_PROTECTED',
                    'errorMsg': f'当前承载力为{field.soilCapacity}，强制土壤保护启用中，不允许生草'
                }
            return None, soil_saver_on, {
                'success': False,
                'error': 'NO_SOIL_CAPACITY',
                'errorMsg': f'当前承载力为{field.soilCapacity}，不允许生草'
            }
        
        return field, soil_saver_on, None
    
    @staticmethod
    @transactional
    async def start_planting(userId: int, kusa_type: Optional[str] = None, overload: bool = False, force: bool = False) -> Dict[str, Any]:
        """开始生草
        
        Args:
            userId: 用户ID
            kusa_type: 生草类型
            overload: 是否过载
            force: 强制指定草种（用于神灵祈愿，跳过草种校验与神灵草二次判定）
        """
        field, _, plant_err = await FarmService._validate_plant_conditions(userId, overload)
        if plant_err:
            return plant_err
        
        actual_type = kusa_type if kusa_type else field.defaultKusaType
        actual_type = "草" if not actual_type else actual_type
        
        spiritual_machine = await itemDB.getItemStorageInfo(userId, '灵性自动分配装置')
        auto_assigned = False
        if spiritual_machine and spiritual_machine.allowUse:
            spiritual_sign = await itemDB.getItemAmount(userId, '灵性标记')
            if not spiritual_sign and not kusa_type:
                actual_type = '不灵草'
                auto_assigned = True
        
        if actual_type != '草' and not force:
            validation = await FarmService._validate_kusa_type(userId, actual_type)
            if not validation['valid']:
                return {
                    'success': False,
                    'error': 'INVALID_KUSA_TYPE',
                    'errorMsg': validation['message']
                }
        
        divine_plugin = await itemDB.getItemStorageInfo(userId, '神灵草基因模块')
        if divine_plugin and divine_plugin.allowUse and actual_type != '不灵草' and not force:
            spiritless_divine_plugin = await itemDB.getItemStorageInfo(userId, '不灵草灵生模块')
            spiritual_sign = await itemDB.getItemAmount(userId, '灵性标记')
            divine_percent = 0.1 if spiritless_divine_plugin and spiritual_sign else 0.05
            if random.random() < divine_percent:
                actual_type = '神灵草'
        
        is_mirroring = False
        mirror_plugin = await itemDB.getItemStorageInfo(userId, '镜中草基因模块')
        if mirror_plugin and mirror_plugin.allowUse and actual_type != '不灵草':
            spare_capacity = await itemDB.getItemAmount(userId, '后备承载力')
            if spare_capacity > 0 and random.random() < 0.5:
                await itemDB.changeItemAmount(userId, '后备承载力', -1)
                is_mirroring = True
        
        if actual_type == "半灵草":
            actual_type = "灵草" if random.random() < 0.5 else "草"
        if actual_type == "半灵巨草":
            actual_type = "巨灵草" if random.random() < 0.5 else "巨草"
        if actual_type == "灵灵草":
            spirit_type_name = ['草', '灵草', '灵草II', '灵草III', '灵草IV', '灵草V', '灵草VI', '灵草VII', '灵草VIII']
            spirit_level = min(8, int(-math.log2(random.random())))
            actual_type = spirit_type_name[spirit_level]
        
        grow_time = random.randint(40, 80)
        bio_gas_effect = 1
        biogas_storage = await itemDB.getItemStorageInfo(userId, '沼气池')
        field_amount = await itemDB.getItemAmount(userId, '草地')
        
        if biogas_storage and biogas_storage.allowUse and actual_type != '不灵草':
            bio_gas_effect = round(random.uniform(0.5, 2), 2)
            black_tea = await itemDB.getItemStorageInfo(userId, '红茶')
            if black_tea and black_tea.allowUse:
                bio_gas_effect = round(random.uniform(1.2, 2), 2)
                await itemDB.changeItemAmount(userId, '红茶', -1)
        
        is_using_kela = False
        kela_storage = await itemDB.getItemStorageInfo(userId, '金坷垃')
        if kela_storage and kela_storage.allowUse and kela_storage.amount >= field_amount:
            is_using_kela = True
            grow_time = math.ceil(grow_time / 2)
            await itemDB.changeItemAmount(userId, '金坷垃', -field_amount)
        
        grow_time = math.ceil(grow_time * KUSA_TYPE_TIME_MULTIPLIER_MAP.get(actual_type, 1))
        grow_time = random.randint(1, 5) if actual_type == "速速草" else grow_time
        
        magic_immediate = False
        magic_quick = False
        spiritless_immediate = False
        
        kusa_speed_magic = await itemDB.getItemAmount(userId, '奈奈的时光魔法')
        if kusa_speed_magic:
            nana_title = await itemDB.getItemAmount(userId, '祝福之色赠予结缘之人')
            immediate_percent = 0.07 if nana_title else 0.007
            magic_immediate = random.random() < immediate_percent
            magic_quick = not magic_immediate and random.random() < 0.07
            
            if magic_immediate:
                grow_time = 0
                await itemDB.updateTimeLimitedItem(userId, '时光胶囊标记', 60)
            elif magic_quick:
                grow_time = math.ceil(grow_time * (1 - 0.777))
        
        spiritless_immediate_plugin = await itemDB.getItemAmount(userId, '不灵草速生模块')
        if spiritless_immediate_plugin and actual_type == "不灵草" and random.random() < 0.5:
            spiritless_immediate = True
            grow_time = 0
        
        plant_costing = PLANT_COSTING_MAP.get(actual_type, 1)
        
        junior_prescient = await itemDB.getItemStorageInfo(userId, '初级生草预知')
        senior_prescient = await itemDB.getItemStorageInfo(userId, '生草预知')
        is_prescient = bool((junior_prescient and junior_prescient.allowUse) or (senior_prescient and senior_prescient.allowUse))
        
        weed_costing = 2 if (junior_prescient and junior_prescient.allowUse and 
                             not (senior_prescient and senior_prescient.allowUse)) else 0
        
        kusa_finish_ts = datetime.timestamp(datetime.now() + timedelta(minutes=grow_time))
        
        soil_capacity_before = field.soilCapacity
        
        await fieldDB.kusaStartGrowing(
            userId, kusa_finish_ts, is_using_kela, bio_gas_effect, actual_type,
            plant_costing, weed_costing, is_prescient, overload, is_mirroring
        )
        
        new_field = await fieldDB.getKusaField(userId)
        base_kusa_num = 10 * random.random()
        final_kusa_num = await FarmService._calculate_kusa_num(new_field, base_kusa_num, soil_capacity_before)
        final_adv_kusa_num = await FarmService._calculate_adv_kusa_num(new_field, soil_capacity_before)
        await fieldDB.updateKusaResult(userId, final_kusa_num, final_adv_kusa_num)
        
        min_predict, max_predict = await FarmService.get_predict(new_field)
        
        if is_prescient:
            predict_info = {
                'isPrescient': True,
                'kusaResult': final_kusa_num,
                'advKusaResult': final_adv_kusa_num
            }
        else:
            predict_info = {
                'isPrescient': False,
                'predictRange': {'min': min_predict, 'max': max_predict}
            }
        
        return {
            'success': True,
            'data': {
                'kusaType': actual_type,
                'growTimeMinutes': grow_time,
                'growTime': grow_time,
                'predictFinishTime': (datetime.now() + timedelta(minutes=grow_time + 1)).isoformat(),
                'soilCapacity': new_field.soilCapacity,
                **predict_info,
                'isMirroring': False,
                'isUsingKela': is_using_kela,
                'biogasEffect': bio_gas_effect,
                'overload': overload,
                'autoAssigned': auto_assigned,
                'magicImmediate': magic_immediate,
                'magicQuick': magic_quick,
                'spiritlessImmediate': spiritless_immediate
            }
        }
    
    @staticmethod
    @transactional
    async def pray_for_divine(userId: int) -> Dict[str, Any]:
        """神灵祈愿：模拟反复"生草+除草"，直到种出神灵草或无法再消耗承载力为止

        只在内存里做草种判定的随机模拟，并累计失败轮次会消耗的资源；
        不逐次真实生草/除草，避免过重开销与对正常生草流、其它道具的干扰。
        成功时只真正种下一次神灵草（走 start_planting 的 force 钩子）。

        注意：失败轮（PRAY_FAILED / PRAY_LIMIT）按业务意图保留已模拟的承载力与道具扣减，
        这些分支必须直接 ``return`` 而不能改抛 ``BizError``，否则会触发回滚并静默退款。
        """
        MAX_ROLLS = 100

        # 前置校验（祈愿专属）
        pray_item = await itemDB.getItemStorageInfo(userId, '神灵祈愿')
        if not pray_item or not pray_item.allowUse:
            return {'success': False, 'error': 'NO_PRAY_ITEM', 'errorMsg': '你未拥有或未启用"神灵祈愿"'}

        divine_plugin = await itemDB.getItemStorageInfo(userId, '神灵草基因模块')
        if not divine_plugin or not divine_plugin.allowUse:
            return {'success': False, 'error': 'NO_DIVINE_PLUGIN', 'errorMsg': '你未拥有或未启用"神灵草基因模块"，无法祈愿出神灵草'}

        # 复用正常生草的前置校验（自动建田、生长中、过载、承载力）
        field, soil_saver_on, plant_err = await FarmService._validate_plant_conditions(userId)
        if plant_err:
            return plant_err

        # 快照各状态（模拟只在副本上运算，不写库）
        cap = field.soilCapacity
        spirit_sign = await itemDB.getItemAmount(userId, '灵性标记')
        spiritless_module = await itemDB.getItemStorageInfo(userId, '不灵草灵生模块')
        has_spiritless_module = bool(spiritless_module and spiritless_module.allowUse)
        fallow_sign = await itemDB.getItemAmount(userId, '休耕标记')
        field_amount = await itemDB.getItemAmount(userId, '草地')
        kela_storage = await itemDB.getItemStorageInfo(userId, '金坷垃')
        kela_on = bool(kela_storage and kela_storage.allowUse)
        kela_amount = kela_storage.amount if kela_storage else 0
        biogas_storage = await itemDB.getItemStorageInfo(userId, '沼气池')
        black_tea = await itemDB.getItemStorageInfo(userId, '红茶')
        tea_on = bool(biogas_storage and biogas_storage.allowUse and black_tea and black_tea.allowUse)
        mirror_plugin = await itemDB.getItemStorageInfo(userId, '镜中草基因模块')
        mirror_on = bool(mirror_plugin and mirror_plugin.allowUse)
        spare_cap = await itemDB.getItemAmount(userId, '后备承载力')
        # 除草侧的承载力成本：与 start_planting 的 weed_costing 口径一致
        # （只有初级生草预知时除草扣2，持有高级生草预知则除草不扣）
        junior_prescient = await itemDB.getItemStorageInfo(userId, '初级生草预知')
        senior_prescient = await itemDB.getItemStorageInfo(userId, '生草预知')
        weed_costing = 2 if (junior_prescient and junior_prescient.allowUse and
                             not (senior_prescient and senior_prescient.allowUse)) else 0

        # 模拟消耗累计（仅统计失败轮次）
        cap_used = 0
        fallow_used = 0
        kela_used = 0
        tea_used = 0
        spare_used = 0
        sign_removed = False

        rolls = 0
        spirit_sign_present = spirit_sign > 0
        success = False

        while rolls < MAX_ROLLS:
            # 停止条件：模拟"真实生草"此时是否还能种（跟随土壤保护装置配置）
            if FarmService._is_capacity_blocked(cap, soil_saver_on):
                break

            rolls += 1

            # 草种判定：与 start_planting 一致。基础固定"草"（跳过灵性自动分配装置强制不灵草），
            # 持有灵性标记且有不灵草灵生模块时概率翻倍；失败轮会随"除草"移除灵性标记
            divine_percent = 0.1 if (spirit_sign_present and has_spiritless_module) else 0.05
            if random.random() < divine_percent:
                success = True
                break

            # 失败轮：累计与真实"生草+除草"一致的开销（生草1点 + 除草weed_costing点）
            cap -= (1 + weed_costing)
            cap_used += (1 + weed_costing)
            if kela_on and kela_amount >= field_amount:
                kela_amount -= field_amount
                kela_used += field_amount
            if tea_on:
                tea_used += 1
            if mirror_on and spare_cap > 0 and random.random() < 0.5:
                spare_cap -= 1
                spare_used += 1
            if spirit_sign_present:
                spirit_sign_present = False
                sign_removed = True
            if fallow_used < fallow_sign:
                fallow_used += 1

        # 一次性落地失败轮次的模拟扣减
        if sign_removed:
            await itemDB.removeTimeLimitedItem(userId, '灵性标记')
        if fallow_used > 0:
            await itemDB.changeItemAmount(userId, '休耕标记', -fallow_used)
        if kela_used > 0:
            await itemDB.changeItemAmount(userId, '金坷垃', -kela_used)
        if tea_used > 0:
            await itemDB.changeItemAmount(userId, '红茶', -tea_used)
        if spare_used > 0:
            await itemDB.changeItemAmount(userId, '后备承载力', -spare_used)
        if cap_used > 0:
            await fieldDB.kusaSoilRecover(userId, -cap_used)

        if success:
            plant_result = await FarmService.start_planting(userId, kusa_type='神灵草', force=True)
            if not plant_result['success']:
                # 失败轮的资源已在事务内扣除，必须抛出以整体回滚
                raise BizError(
                    plant_result.get('error', 'PLANT_FAILED'),
                    plant_result.get('errorMsg', '祈愿成功但种植失败'),
                    errorMsg=plant_result.get('errorMsg', '祈愿成功但种植失败'),
                )
            # 祈愿次数一并放入 data（前端拦截器会解包 data，顶层 rolls 会被丢弃）
            plant_data = plant_result['data']
            plant_data['prayRolls'] = rolls
            return {'success': True, 'rolls': rolls, 'data': plant_data}
        else:
            if rolls >= MAX_ROLLS:
                return {
                    'success': False,
                    'error': 'PRAY_LIMIT',
                    'errorMsg': f'祈愿了{rolls}次仍未种出神灵草，已达到祈愿次数上限',
                    'rolls': rolls
                }
            return {
                'success': False,
                'error': 'PRAY_FAILED',
                'errorMsg': f'祈愿了{rolls}次，未能种出神灵草，已停止祈愿',
                'rolls': rolls
            }
    
    @staticmethod
    @transactional
    async def weed(userId: int) -> Dict[str, Any]:
        """除草（主动清除正在生长的草，不获得产物）"""
        field = await fieldDB.getKusaField(userId)

        if not field:
            return {'success': False, 'error': 'FIELD_NOT_FOUND'}

        if not field.kusaFinishTs:
            return {'success': False, 'error': 'NO_KUSA_TO_HARVEST'}

        weeder = await itemDB.getItemAmount(userId, '除草机')
        if not weeder:
            return {'success': False, 'error': 'NO_WEEDER'}

        await fieldDB.kusaStopGrowing(field, True)
        await itemDB.removeTimeLimitedItem(userId, '灵性标记')

        fallow_sign = await itemDB.getItemAmount(userId, '休耕标记')
        if fallow_sign:
            await itemDB.changeItemAmount(userId, '休耕标记', -1)

        return {'success': True, 'message': '除草成功', 'data': {'action': 'weed_removal'}}
    
    @staticmethod
    async def set_default_type(userId: int, kusa_type: Optional[str]) -> Dict[str, Any]:
        """设置默认草种"""
        validation = await FarmService._validate_kusa_type(userId, kusa_type)
        if not validation['valid']:
            return {
                'success': False,
                'error': 'INVALID_KUSA_TYPE',
                'message': validation['message']
            }
        
        field = await fieldDB.getKusaField(userId)
        if not field:
            from core.db.models import KusaField
            unified_user = await user_db.getUnifiedUser(userId)
            field = await KusaField.create(
                user=unified_user,
                soilCapacity=25,
                defaultKusaType="草"
            )
        await fieldDB.updateDefaultKusaType(userId, kusa_type)
        if kusa_type == '草':
            return {
                'success': True,
                'message': '你的生草默认草种已经设置为普通草',
                'defaultKusaType': '草'
            }
        else:
            return {
                'success': True,
                'message': f'你的生草默认草种已经设置为{kusa_type}',
                'defaultKusaType': kusa_type
            }
    
    @staticmethod
    async def recover_capacity(userId: int, amount: Optional[int] = None) -> Dict[str, Any]:
        """补充承载力"""
        field = await fieldDB.getKusaField(userId)
        
        if not field:
            return {'success': False, 'error': 'FIELD_NOT_FOUND', 'message': '田地不存在'}
        
        if field.soilCapacity >= 25:
            return {'success': False, 'error': 'ALREADY_FULL', 'message': '当前承载力是满的'}
        
        to_full = 25 - field.soilCapacity
        need = min(to_full, amount) if amount else to_full
        
        spare = await itemDB.getItemAmount(userId, '后备承载力')
        
        actual_need = min(need, spare)
        
        if actual_need <= 0:
            return {
                'success': False,
                'error': 'INSUFFICIENT_SPARE',
                'message': '后备承载力不足',
                'available': spare,
                'needed': need
            }
        
        await itemDB.changeItemAmount(userId, '后备承载力', -actual_need)
        await fieldDB.kusaSoilRecover(userId, actual_need)
        
        return {
            'success': True,
            'message': f'承载力提升了{actual_need}点',
            'recovered': actual_need,
            'newCapacity': field.soilCapacity + actual_need
        }
    
    @staticmethod
    async def get_predict(field) -> tuple[int, int]:
        """获取生草预估"""
        min_p = await FarmService._calculate_kusa_num(field, 0)
        max_p = await FarmService._calculate_kusa_num(field, 10)
        return min_p, max_p
    
    @staticmethod
    async def get_history(userId: int, limit: int = 20) -> List[Dict[str, Any]]:
        """获取生草历史"""
        history = await fieldDB.getRecentKusaHistory(userId, limit)
        return [
            {
                'timestamp': h.createTimeTs,
                'kusaType': h.kusaType,
                'kusaResult': h.kusaResult,
                'advKusaResult': h.advKusaResult
            }
            for h in history
        ]
    
    @staticmethod
    async def get_grass_stats(userId: int = None, period: str = '24小时') -> Dict[str, Any]:
        """
        统一生草统计方法

        Args:
            userId: 用户ID，为None时只返回全服统计
            period: 统计周期 ('24小时', '昨日', '上周', '总计')

        Returns:
            Dict: 包含 personal（如有userId）和 total 统计信息
        """
        result = {}

        if period == "总计":
            if userId is not None:
                personal_row = await fieldDB.kusaHistoryReport(userId)
                result['personal'] = {
                    'count': personal_row.get('count') or 0,
                    'sumKusa': personal_row.get('sumKusa') or 0,
                    'sumAdvKusa': personal_row.get('sumAdvKusa') or 0,
                    'avgKusa': round(personal_row.get('avgKusa') or 0, 2),
                    'avgAdvKusa': round(personal_row.get('avgAdvKusa') or 0, 2)
                }

            total_row = await fieldDB.kusaHistoryTotalReport()
            total_count = total_row.get('count') or 0
            result['total'] = {
                'count': total_count,
                'sumKusa': total_row.get('sumKusa') or 0,
                'sumAdvKusa': total_row.get('sumAdvKusa') or 0,
                'avgKusa': round((total_row.get('sumKusa') or 0) / total_count, 2) if total_count > 0 else 0,
                'avgAdvKusa': round((total_row.get('sumAdvKusa') or 0) / total_count, 2) if total_count > 0 else 0
            }
            return result

        now = datetime.now()
        today_start = datetime(now.year, now.month, now.day, 0, 0, 0)

        if period == "24小时":
            end_time = now
            interval = 86400
        elif period == "昨日":
            end_time = today_start
            interval = 86400
        elif period == "上周":
            monday_start = today_start - timedelta(days=now.weekday())
            end_time = monday_start
            interval = 604800
        else:
            raise ValueError(f"无效的统计周期: {period}")

        result = {}

        if userId is not None:
            personal_row = await fieldDB.kusaHistoryReport(userId, end_time, interval)
            result['personal'] = {
                'count': personal_row.get('count') or 0,
                'sumKusa': personal_row.get('sumKusa') or 0,
                'sumAdvKusa': personal_row.get('sumAdvKusa') or 0,
                'avgKusa': round(personal_row.get('avgKusa') or 0, 2),
                'avgAdvKusa': round(personal_row.get('avgAdvKusa') or 0, 2)
            }

        total_row = await fieldDB.kusaHistoryTotalReport(interval, endTime=end_time)
        total_count = total_row.get('count') or 0
        result['total'] = {
            'count': total_count,
            'sumKusa': total_row.get('sumKusa') or 0,
            'sumAdvKusa': total_row.get('sumAdvKusa') or 0,
            'avgKusa': round((total_row.get('sumKusa') or 0) / total_count, 2) if total_count > 0 else 0,
            'avgAdvKusa': round((total_row.get('sumAdvKusa') or 0) / total_count, 2) if total_count > 0 else 0
        }

        return result

    @staticmethod
    async def get_available_types(userId: int) -> List[Dict[str, Any]]:
        """获取可用草种"""
        grass_types = ['草', '巨草', '巨巨草', '速草', '速速草',
                      '灵草', '半灵草', '灵灵草', '半灵巨草', '不灵草']
        
        available = []
        for gtype in grass_types:
            if gtype == '草':
                available.append({'name': '草', 'displayName': '普通草', 'available': True})
            else:
                gene_name = f"{gtype}基因图谱"
                item = await itemDB.getItem(gene_name)
                if item:
                    info = await itemDB.getItemStorageInfo(userId, gene_name)
                    available.append({'name': gtype, 'displayName': gtype, 'available': info is not None})
        
        # 神灵祈愿：拥有并启用时，提供"神灵草（祈愿）"选项
        pray_item_def = await itemDB.getItem('神灵祈愿')
        if pray_item_def:
            pray_item = await itemDB.getItemStorageInfo(userId, '神灵祈愿')
            if pray_item and pray_item.allowUse:
                available.append({'name': '神灵草', 'displayName': '神灵草（祈愿）', 'available': True, 'isPray': True})
        
        return available
    
    @staticmethod
    async def _validate_kusa_type(userId: int, kusa_type: str) -> Dict[str, Any]:
        """验证草种"""
        if kusa_type == '草':
            return {'valid': True}
        
        gene_name = f"{kusa_type}基因图谱"
        item = await itemDB.getItem(gene_name)
        if not item:
            return {'valid': False, 'message': '草种不存在'}
        
        info = await itemDB.getItemStorageInfo(userId, gene_name)
        if not info:
            return {'valid': False, 'message': '无法种植这种草'}
        
        return {'valid': True}
    
    @staticmethod
    async def _calculate_kusa_num(field, base_kusa: float, soil_capacity_before: Optional[int] = None) -> int:
        """计算生草产量"""
        user = await baseDB.getKusaUser(field.user_id)
        field_amount = await itemDB.getItemAmount(field.user_id, '草地')
        double_magic = await itemDB.getItemAmount(field.user_id, '双生法术卷轴')
        spiritual_sign = await itemDB.getItemAmount(field.user_id, '灵性标记')
        fallow_sign = await itemDB.getItemAmount(field.user_id, '休耕标记')
        fallow_effect = [1, 2, 3][fallow_sign] if 0 < fallow_sign < 3 else 1
        kusa_tech_effect = await FarmService._get_kusa_tech_effect(field.user_id)
        soil_capacity_for_calc = soil_capacity_before if soil_capacity_before is not None else field.soilCapacity
        soil_effect = 1 - 0.1 * (10 - soil_capacity_for_calc) if soil_capacity_for_calc <= 10 else 1
        
        kusa_num = base_kusa
        kusa_num += 0.5 * (2 ** (user.vipLevel - 1)) if user.vipLevel > 0 else 0
        kusa_num *= KUSA_TYPE_EFFECT_MAP.get(field.kusaType, 1)
        kusa_num *= 2 if field.isUsingKela else 1
        kusa_num *= 2 if field.isMirroring else 1
        kusa_num *= 2 if double_magic else 1
        kusa_num *= 2 if spiritual_sign else 1
        kusa_num *= field.biogasEffect
        kusa_num *= field_amount
        kusa_num *= soil_effect
        kusa_num *= kusa_tech_effect
        kusa_num *= fallow_effect
        return math.ceil(kusa_num)
    
    @staticmethod
    async def _calculate_adv_kusa_num(field, soil_capacity_before: Optional[int] = None) -> int:
        """计算草之精华产量"""
        adv_level = await itemDB.getTechLevel(field.user_id, '生草质量')
        soil_capacity_for_calc = soil_capacity_before if soil_capacity_before is not None else field.soilCapacity
        soil_effect = 1 - 0.1 * (10 - soil_capacity_for_calc) if soil_capacity_for_calc <= 10 else 1
        prob = ADV_KUSA_PROBABILITY_DICT[adv_level] * soil_effect
        
        adv_num = 0
        if adv_level >= 3:
            while random.random() < prob:
                adv_num += 1
        else:
            if random.random() < prob:
                adv_num = 1
        
        must_grow = await itemDB.getItemAmount(field.user_id, '生草控制论')
        spiritual_sign = await itemDB.getItemStorageInfo(field.user_id, '灵性标记')
        fallow_sign = await itemDB.getItemAmount(field.user_id, '休耕标记')
        fallow_effect = [1, 2, 3][fallow_sign] if 0 < fallow_sign < 3 else 1
        
        adv_num = 1 if must_grow and adv_num == 0 else adv_num
        adv_num *= ADV_KUSA_TYPE_EFFECT_MAP.get(field.kusaType, 1)
        adv_num *= 2 if spiritual_sign and field.kusaType != '不灵草' else 1
        adv_num *= 2 if field.isMirroring else 1
        adv_num *= fallow_effect
        return math.floor(adv_num)
    
    @staticmethod
    async def _get_kusa_tech_effect(userId: int) -> float:
        """获取生草科技效果"""
        level = await itemDB.getTechLevel(userId, '生草数量')
        return KUSA_TECH_LEVEL_EFFECT_DICT.get(level, 1)
    
    @staticmethod
    async def get_available_kusa_types(userId: int) -> List[Dict[str, Any]]:
        """获取可种植的草类型（别名）"""
        return await FarmService.get_available_types(userId)
    
    @staticmethod
    async def release_spare_capacity(userId: int) -> Dict[str, Any]:
        """释放后备承载力"""
        field = await fieldDB.getKusaField(userId)
        if not field:
            return {'success': False, 'error': 'FIELD_NOT_FOUND'}
        
        spare = await itemDB.getItemAmount(userId, '后备承载力')
        if spare <= 0:
            return {'success': False, 'error': 'NO_SPARE_CAPACITY'}
        
        needed = 25 - field.soilCapacity
        if needed <= 0:
            return {'success': False, 'error': 'ALREADY_FULL'}
        
        release_amount = min(spare, needed)
        await itemDB.changeItemAmount(userId, '后备承载力', -release_amount)
        await fieldDB.kusaSoilRecover(userId, release_amount)
        
        return {
            'success': True,
            'message': f'已释放{release_amount}点后备承载力',
            'released': release_amount,
            'newCapacity': min(field.soilCapacity + release_amount, 25)
        }
    
    @staticmethod
    async def check_overload_magic(userId: int) -> Dict[str, Any]:
        """检查是否有过载魔法"""
        overload_magic = await itemDB.getItemAmount(userId, '奈奈的过载魔法')
        return {'hasOverloadMagic': overload_magic > 0}

    # ==================== 生草结算 ====================

    @staticmethod
    async def settle_due_fields(limit: int = 2) -> List[Dict[str, Any]]:
        """生草结算轮询入口（scheduler 每 15 秒调用）

        扫描到期田地批量结算，每轮最多处理 limit 块。
        返回结算事件列表，由调用方分发通知。
        """
        finished_fields = await fieldDB.getAllKusaField(onlyFinished=True)
        time_capsule_user_ids = await itemDB.getUserIdListByItem('时光胶囊标记')

        results = []
        for field in finished_fields[:limit]:
            result = await FarmService.settle_field(
                field, time_capsule=field.user_id in time_capsule_user_ids
            )
            if result:
                results.append(result)
        return results

    @staticmethod
    async def settle_field(field, time_capsule: bool = False) -> Optional[Dict[str, Any]]:
        """单块田生草结算：完成全部 DB 写入，返回事件描述

        本方法不做任何网络发送，QQ 消息与围殴激活以 actions 列表返回，
        由调用方（scheduler 经通知通道推送 / bot 本地命令直接调用）执行。

        返回 {'web': <web通知payload>, 'actions': [...]}，action 类型：
          {'action': 'private', 'userId': int, 'tag': str, 'message': str}   私聊消息
            tag：capsule（时光胶囊）/ harvest（生草完毕）/ overload（过载）
          {'action': 'group', 'message': str}                    主群消息（群号由 bot 决定）
          {'action': 'robbing', 'targetId': int, 'robLimit': int, 'extraKusaAdv': bool}  围殴激活
        """
        # 单块田的 DB 写入放在同一事务内：避免"已加草但未清田地"时下一轮被重复结算
        from tortoise.transactions import in_transaction
        async with in_transaction():
            return await FarmService._settle_field_core(field, time_capsule)

    @staticmethod
    async def _settle_field_core(field, time_capsule: bool = False) -> Optional[Dict[str, Any]]:
        if not field.kusaFinishTs:
            return None

        actions = []

        if time_capsule:
            actions.append({
                'action': 'private', 'userId': field.user_id, 'tag': 'capsule',
                'message': '时光胶囊启动！奈奈发动了时光魔法，使本次生草立即完成且不消耗承载力喵(⑅˘̤ ᵕ˘̤)*♡*'
            })
            await itemDB.removeTimeLimitedItem(field.user_id, '时光胶囊标记')

        await baseDB.changeKusaAndAdvKusa(field.user_id, field.kusaResult, field.advKusaResult)

        output_msg = f'你的{field.kusaType}生了出来！获得了{field.kusaResult}草。'
        if field.advKusaResult:
            output_msg += f'额外获得{field.advKusaResult}草之精华！'

        if field.advKusaResult > 0:
            await FarmService._good_news_report(field, actions)

        if await itemDB.getItemAmount(field.user_id, '纯酱的生草魔法'):
            await FarmService._get_chain_bonus(field, actions)

        if field.overloadOnHarvest:
            await FarmService._get_overload_bonus(field, actions)

        if field.kusaType == "不灵草":
            await itemDB.updateTimeLimitedItem(field.user_id, '灵性标记', 24 * 3600)
        else:
            await itemDB.removeTimeLimitedItem(field.user_id, '灵性标记')

        fallow_sign = await itemDB.getItemAmount(field.user_id, '休耕标记')
        if fallow_sign:
            await itemDB.changeItemAmount(field.user_id, '休耕标记', -1)

        await fieldDB.kusaHistoryAdd(field)

        web_payload = {
            'userId': field.user_id,
            'kusaType': field.kusaType,
            'kusaResult': field.kusaResult,
            'advKusaResult': field.advKusaResult,
            'soilCapacity': field.soilCapacity
        }

        await fieldDB.kusaStopGrowing(field, False)

        if await baseDB.getFlagValue(field.user_id, '生草结果提示'):
            actions.append({
                'action': 'private', 'userId': field.user_id, 'tag': 'harvest',
                'message': output_msg
            })

        if time_capsule:
            await fieldDB.kusaSoilRecover(field.user_id)

        return {'web': web_payload, 'actions': actions}

    @staticmethod
    async def _good_news_report(field, actions):
        """喜报判定（报告文本在此生成，发送由 bot 完成）"""
        quality_level = await itemDB.getTechLevel(field.user_id, '生草质量')

        if quality_level >= 2:
            history = await fieldDB.getRecentKusaHistory(field.user_id, 40)
            no_kusa_adv_count = next((i for i, h in enumerate(history) if h.advKusaResult > 0), len(history))
            count_thresholds = math.log(1 / 200, 1 - ADV_KUSA_PROBABILITY_DICT[quality_level])

            if no_kusa_adv_count > count_thresholds:
                await FarmService._send_report(field, '悲报', actions, sad_news_count=no_kusa_adv_count)

        if quality_level >= 3:
            adv_kusa_effect = ADV_KUSA_TYPE_EFFECT_MAP.get(field.kusaType, 1)
            mirroring_effect = 2 if field.isMirroring else 1
            spiritual_sign = await itemDB.getItemAmount(field.user_id, '灵性标记')
            spiritual_effect = 2 if spiritual_sign else 1
            fallow_sign = await itemDB.getItemAmount(field.user_id, '休耕标记')
            fallow_effect = [1, 2, 3][fallow_sign] if 0 < fallow_sign < 3 else 1

            base_adv_kusa = field.advKusaResult / adv_kusa_effect / spiritual_effect / fallow_effect / mirroring_effect
            adv_kusa_thresholds = math.log(1 / 200, ADV_KUSA_PROBABILITY_DICT[quality_level])

            if base_adv_kusa >= adv_kusa_thresholds:
                await FarmService._send_report(field, '质量喜报', actions)
                return

        if field.advKusaResult > 120:
            await FarmService._send_report(field, '草精喜报', actions)

    @staticmethod
    async def _get_chain_bonus(field, actions):
        """连号奖励"""
        chains = re.findall(r'0{3,}|1{3,}|2{3,}|3{3,}|4{3,}|5{3,}|6{3,}|7{3,}|8{3,}|9{3,}', str(field.kusaResult))
        chain_bonus_total = 0

        for chain_str in chains:
            chain_bonus = _get_chain_bonus_amount(chain_str)
            chain_bonus_total += chain_bonus
            if len(chain_str) >= 4 and chain_bonus > 18:
                await FarmService._send_report(field, '连号喜报', actions, chain_str=chain_str)

        await baseDB.changeAdvKusa(field.user_id, chain_bonus_total)
        field.advKusaResult += chain_bonus_total

    @staticmethod
    async def _get_overload_bonus(field, actions):
        """过载奖励（基础3n小时，有称号优化为2n；n为草数去重位数）"""
        distinct_digits_count = len(set(str(field.kusaResult)))
        adv_kusa_num = distinct_digits_count * 2

        nana_title = await itemDB.getItemAmount(field.user_id, '祝福之色赠予结缘之人')
        overload_hour = distinct_digits_count * 2 if nana_title else distinct_digits_count * 3
        overload_seconds = int(overload_hour * 3600)

        await baseDB.changeAdvKusa(field.user_id, adv_kusa_num)
        await itemDB.updateTimeLimitedItem(field.user_id, '过载标记', overload_seconds)

        actions.append({
            'action': 'private', 'userId': field.user_id, 'tag': 'overload',
            'message': f'注意：你的草地进入了{overload_hour}小时的过载。你通过过载生草额外获得了{adv_kusa_num}个草之精华！'
        })

    @staticmethod
    async def _send_report(field, report_type, actions, sad_news_count=0, chain_str=""):
        """生成报告文本与共享魔法加成（DB 部分），发送/围殴激活由 bot 按 actions 执行"""
        user = await baseDB.getKusaUser(field.user_id)
        user_qq = await user_db.getRealQQByUserId(field.user_id)
        user_name = user.name if user and user.name else (user_qq or str(field.user_id))
        user_title = user.title if user and user.title else ""
        display_name = f"「{user_title}」{user_name}" if user_title else user_name
        report_str = ""

        if report_type == '悲报':
            quality_level = await itemDB.getTechLevel(field.user_id, '生草质量')
            item_name = "生草质量" + intToRomanNum(quality_level)
            report_str = f"喜报\n玩家 {display_name} 使用 {item_name} 在连续{sad_news_count}次生草中未获得草之精华！"

        if report_type in ['质量喜报', '草精喜报']:
            kusa_type = field.kusaType if field.kusaType else "普通草"
            report_str = f"喜报\n玩家 {display_name} 使用 {kusa_type} 获得了{field.advKusaResult}个草之精华！大家快来围殴他吧！"

        if report_type == '连号喜报':
            chain_bonus = _get_chain_bonus_amount(chain_str)
            report_str = f"喜报\n魔法少女纯酱为生{field.kusaType}达成{_get_chain_length_str(chain_str)}的玩家 {display_name} 召唤了额外的{chain_bonus}草之精华喵(*^▽^)/★*☆"

        if not report_str:
            return

        actions.append({'action': 'group', 'message': report_str})

        if '喜报' in report_type:
            # 围殴激活（bot 内存态）与共享魔法持有者加成（DB）
            share_magic = await itemDB.getItemAmount(field.user_id, '除草器的共享魔法')
            actions.append({
                'action': 'robbing', 'targetId': field.user_id,
                'robLimit': field.kusaResult, 'extraKusaAdv': bool(share_magic)
            })
            share_user_id_list = await itemDB.getUserIdListByItem('除草器的共享魔法')
            for share_user_id in share_user_id_list:
                if report_type in ['质量喜报', '草精喜报']:
                    await baseDB.changeAdvKusa(share_user_id, 1)
                if report_type == '连号喜报':
                    await baseDB.changeKusa(share_user_id, int(chain_str))
