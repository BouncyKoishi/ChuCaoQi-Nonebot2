# Bot 图片卡片渲染层

这里是所有指令回复图片的共享入口；仓库卡片是第一份完整范例。

## 先记住三条

1. **一条指令只维护一个卡片模块**：`renderers/<name>_card.py`。配色、字号、间距等主题常量放在该模块顶部的主题区，不再为单条指令另建 theme/format/inventory/components 文件。
2. **只有真正跨指令复用的代码才下沉**：目前只有 `kit.py`（Pillow 字体、emoji、测量、裁切等基础能力）和 `delivery.py`（统一异步发送）。某段逻辑只在仓库里复用、尚未被第二张卡片使用，就先留在仓库自己的模块里；等出现第二个消费者再提升，不提前造层。
3. **渲染器保持纯同步**：输入现成数据与展示参数，返回 PNG 字节；不查数据库、不读 NoneBot 上下文、不发消息。取数走 `core/services`；权限、凭证扣减、回退文案、渲染参数等用例编排留在插件。

## 目录

- `kit.py`：跨卡片复用的 Pillow 基础能力（字体、emoji 回退、测量、文本裁切等）。
- `delivery.py`：统一异步发送入口 `send_card(...)`，负责发图能力检查、工作线程、绘图锁与文字回退。
- `warehouse_card.py`：仓库指令的全部卡片逻辑，一个模块内含共享的仓库展示数据、文本格式、两套主题以及两个公开渲染函数：
  - `render_warehouse_brief_card(...)`：`!仓库` 默认简要版，1080px 白底，三项主数据 + YAML `brief_items` 配置的重点资产网格，底部引导使用 `!仓库详情`。
  - `render_warehouse_detail_card(...)`：`!仓库详情` 的 880px 白底长版，展示完整资产、G 市持仓和道具。
- `resources/renderers/common/`：跨卡片共享字体、插画等资源。
- `resources/renderers/warehouse/`：仓库专用图标与 `inventory_meta.yaml`。YAML 只放展示元数据（展示清单、分组、顺序、图标映射）；类型、数量上限、可控状态等业务属性由 core 服务返回。

## 插件调用

插件只负责指令解析、权限/凭证等副作用、回退文案和渲染参数；两条仓库指令共用同一段处理流程：

```python
from renderers.delivery import send_card
from renderers.warehouse_card import render_warehouse_brief_card

await send_card(
    ctx, matcher, render_warehouse_brief_card,
    fallback_text=fallback_text,
    quoted=False,  # 直接发送，不引用触发消息
    warehouse_data=result,
    name=display_name,
    contact_text=contact_text,
    title=title,
    daily_production=daily_production,
)
```

`!仓库` 传 `render_warehouse_brief_card`，`!仓库详情` 传 `render_warehouse_detail_card`；侦察查询每次各扣 1 张侦察凭证。名字回退统一为：昵称 → 裸 QQ 号 → `UIDX`，图片与文字回退口径一致。

## 后续卡片怎么长

先把该指令的取数、展示口径、主题参数和绘制写完，放进一个 `xxx_card.py`；确实被第二张卡片复用时，再把通用部分提炼到 `kit.py` 或新的共享模块。只有当卡片需要复用另一张卡片的业务数据结构时，才考虑独立 `<name>_inventory.py` / `<name>_format.py` 之类的模块，不要默认给每条指令预铺多层文件。
