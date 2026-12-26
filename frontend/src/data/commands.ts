import { USER_NAME_MAX_LENGTH } from '@/utils/userName'

export interface CommandTag {
  text: string
  type?: '' | 'success' | 'warning' | 'danger' | 'info'
}

export interface Command {
  name: string
  aliases?: string[]
  params?: string
  description: string
  details?: string[]
  tags?: CommandTag[]
  category: string
  subcategory: string
}

export const commands: Command[] = [
  {
    name: '生草',
    params: '[草种名称]',
    description: '开始种植草，可指定草种。',
    details: [
      '不指定草种时使用默认草种',
      '正在生草或土地过载时无法使用，需要消耗承载力',
      '拥有[神灵祈愿]时可用“神灵草”作为草种'
    ],
    tags: [{ text: '消耗承载力', type: 'warning' }],
    category: '生草系统',
    subcategory: '生草'
  },
  {
    name: '过载生草',
    params: '[草种名称]',
    description: '使用过载魔法生草，收获额外草之精华，但土地会进入过载状态。',
    details: [
      '需要拥有“奈奈的过载魔法”',
      '拥有“祝福之色赠予结缘之人”称号可缩短过载时间'
    ],
    tags: [{ text: '需奈奈的过载魔法', type: 'warning' }],
    category: '生草系统',
    subcategory: '生草'
  },
  {
    name: '除草',
    params: '',
    description: '清除当前正在生长的草，需要拥有除草机。',
    details: [
      '开启“除草后自动生草”后，除草会自动开始下一轮生草'
    ],
    tags: [{ text: '需除草机', type: 'warning' }],
    category: '生草系统',
    subcategory: '生草'
  },
  {
    name: '百草园',
    params: '',
    description: '查看农田状态和当前生草进度。',
    category: '生草系统',
    subcategory: '生草'
  },
  {
    name: '默认草种',
    params: '[草种名称]',
    description: '设置默认草种，不指定时设为“草”（普通草）。',
    details: [
      '仅对 Bot 端生草指令生效，对 Web 端无效'
    ],
    category: '生草系统',
    subcategory: '生草'
  },
  {
    name: '承载力补充',
    aliases: ['补充承载力'],
    params: '[补充数量]',
    description: '消耗后备承载力补充土壤承载力，不指定数量则补充到满。',
    tags: [{ text: '消耗后备承载力', type: 'warning' }],
    category: '生草系统',
    subcategory: '生草'
  },
  {
    name: '生草简报',
    params: '',
    description: '查看最近24小时的生草统计。',
    category: '生草系统',
    subcategory: '生草'
  },
  {
    name: '生草日报',
    params: '',
    description: '查看昨日的生草统计。',
    category: '生草系统',
    subcategory: '生草'
  },
  {
    name: '生草周报',
    params: '',
    description: '查看上周的生草统计。',
    category: '生草系统',
    subcategory: '生草'
  },
  {
    name: '生草总计',
    params: '',
    description: '查看历史全部生草统计。',
    category: '生草系统',
    subcategory: '生草'
  },

  {
    name: '仓库',
    params: '[qq=QQ号]',
    description: '查看仓库简要信息，包括主要资产和日产概况。',
    details: [
      '不带参数查看自己的仓库',
      '带qq=QQ号可查看他人仓库，每次消耗1张侦察凭证',
      '查看完整仓库信息请使用"仓库详情"'
    ],
    tags: [{ text: '消耗1个侦察凭证', type: 'warning' }],
    category: '生草系统',
    subcategory: '仓库与能力'
  },
  {
    name: '仓库详情',
    params: '[qq=QQ号]',
    description: '查看完整的仓库信息。',
    details: [
      '不带参数查看自己的仓库',
      '带qq=QQ号可查看他人仓库，每次消耗1张侦察凭证'
    ],
    tags: [{ text: '消耗1个侦察凭证', type: 'warning' }],
    category: '生草系统',
    subcategory: '仓库与能力'
  },
  {
    name: '能力',
    params: '',
    description: '查看自己拥有的能力和图纸。',
    category: '生草系统',
    subcategory: '仓库与能力'
  },
  {
    name: '改名',
    params: '新名字',
    description: `修改自己的显示名称，最长${USER_NAME_MAX_LENGTH}个字符（按 Unicode 码点计算，首尾空格不计）。`,
    category: '生草系统',
    subcategory: '仓库与能力'
  },
  {
    name: '称号',
    params: '',
    description: '查看自己当前可用的称号列表。',
    details: [
      '可使用"修改称号"指令来更改当前展示的称号'
    ],
    category: '生草系统',
    subcategory: '仓库与能力'
  },
  {
    name: '修改称号',
    params: '[称号名称]',
    description: '修改仓库中展示的称号；不带参数则恢复默认称号。',
    category: '生草系统',
    subcategory: '仓库与能力'
  },
  {
    name: '配置列表',
    params: '',
    description: '查看所有可用的配置项及其当前开关状态（on/off）。',
    category: '生草系统',
    subcategory: '仓库与能力'
  },
  {
    name: '配置',
    params: '配置名 on/off',
    description: '设置指定配置项的开关状态，使用on开启或off关闭。',
    details: [
      '可使用“配置列表”查看所有可用配置项'
    ],
    category: '生草系统',
    subcategory: '仓库与能力'
  },
  {
    name: '草压缩',
    params: '[数量]',
    description: '将草压缩为草之精华，每1个需要消耗1,000,000草。',
    details: [
      '不填数量时默认压缩1个',
      '需要拥有“草压缩基地”'
    ],
    tags: [{ text: '消耗草', type: 'warning' }],
    category: '生草系统',
    subcategory: '仓库与能力'
  },
  {
    name: '信息员升级',
    params: '',
    description: '消耗草提升信息员等级。',
    details: [
      '当前达到Lv4后需使用“进阶信息员升级”'
    ],
    tags: [{ text: '消耗草', type: 'warning' }],
    category: '生草系统',
    subcategory: '仓库与能力'
  },
  {
    name: '进阶信息员升级',
    params: '',
    description: '消耗草之精华提升进阶信息员等级。',
    details: [
      '需先达到Lv4；Lv8为最高级'
    ],
    tags: [{ text: '消耗草之精华', type: 'warning' }],
    category: '生草系统',
    subcategory: '仓库与能力'
  },

  {
    name: '商店',
    params: '[全部]',
    description: '查看以草为货币的商店物品列表。',
    details: [
      '输入“全部”或“all”可查看全部物品'
    ],
    category: '生草系统',
    subcategory: '商店与道具'
  },
  {
    name: '进阶商店',
    params: '[全部]',
    description: '查看以草之精华为货币的商店物品列表。',
    details: [
      '输入“全部”或“all”可查看全部物品'
    ],
    category: '生草系统',
    subcategory: '商店与道具'
  },
  {
    name: '建筑商店',
    aliases: ['核心商店'],
    params: '[全部]',
    description: '查看以自动化核心为货币的建筑商店物品。',
    details: [
      '输入“全部”或“all”可查看全部物品'
    ],
    category: '生草系统',
    subcategory: '商店与道具'
  },
  {
    name: '商店帮助',
    params: '',
    description: '查看商店与道具系统的帮助说明。',
    category: '生草系统',
    subcategory: '商店与道具'
  },
  {
    name: '查询',
    aliases: ['道具详情'],
    params: '物品名',
    description: '查询生草系统物品的详细信息。',
    details: [
      '抽奖物品请使用“物品详情”查询'
    ],
    category: '生草系统',
    subcategory: '商店与道具'
  },
  {
    name: '购买',
    params: '物品名 [数量]',
    description: '从商店购买指定物品，数量默认为1。',
    details: [
      '数量支持k/m/b后缀',
      '浮动价格物品购买时需要回复y确认'
    ],
    category: '生草系统',
    subcategory: '商店与道具'
  },
  {
    name: '出售',
    params: '物品名 [数量]',
    description: '将指定物品出售给商店，获得对应货币，数量默认为1。',
    details: [
      '仅支持有出售价的物品，浮动价格物品不可出售'
    ],
    category: '生草系统',
    subcategory: '商店与道具'
  },
  {
    name: '转让',
    aliases: ['道具转让'],
    params: '物品名 [数量] qq=目标QQ号',
    description: '将指定物品转让给其他用户。',
    details: [
      '需要用qq=QQ号指定接收者，数量默认为1并支持k/m/b后缀',
      '仅可转让标记为可转让的生草系统物品，接收者需拥有生草账户'
    ],
    category: '生草系统',
    subcategory: '商店与道具'
  },
  {
    name: '销毁',
    params: '物品名 [数量]',
    description: '销毁自己持有的指定物品，不返还任何资源。',
    details: [
      '仅支持财产与道具类物品，数量默认为1',
      '执行前需二次确认，销毁不可逆且不返还任何资源'
    ],
    category: '生草系统',
    subcategory: '商店与道具'
  },
  {
    name: '启用',
    aliases: ['道具启用'],
    params: '物品名',
    description: '启用指定物品的效果，仅对可控制的物品有效。',
    category: '生草系统',
    subcategory: '商店与道具'
  },
  {
    name: '禁用',
    aliases: ['道具禁用'],
    params: '物品名',
    description: '禁用指定物品的效果，仅对可控制的物品有效。',
    category: '生草系统',
    subcategory: '商店与道具'
  },
  {
    name: '合成',
    params: '目标物品名 [数量]',
    description: '使用奖券合成机将低级奖券合成为高级奖券。',
    details: [
      '需要拥有“奖券合成机”',
      '10个十连券可合成1个高级十连券',
      '10个高级十连券可合成1个特级十连券',
      '10个特级十连券可合成1个天琴十连券',
      '数量默认为1，表示要合成的目标物品数量'
    ],
    tags: [{ text: '需奖券合成机', type: 'warning' }],
    category: '生草系统',
    subcategory: '商店与道具'
  },

  {
    name: '发草包',
    params: 'num=个数 kusa=总草数',
    description: '发放一个草包，指定人数和总草数，其他玩家可抢草包获取随机草。',
    details: [
      '只能在除草器主群中使用',
      'num为可抢人数，kusa为草包总草数，支持k/m/b后缀',
      '草包1小时后超时，未抢完的草会退还给发放者'
    ],
    tags: [{ text: '主群限定', type: 'warning' }],
    category: '生草系统',
    subcategory: '用户交互'
  },
  {
    name: '抢草包',
    params: '',
    description: '抢当前所有可抢的草包，随机获得草。',
    details: [
      '只能在除草器主群中使用',
      '每个草包只能抢一次'
    ],
    tags: [{ text: '主群限定', type: 'warning' }],
    category: '生草系统',
    subcategory: '用户交互'
  },
  {
    name: '围殴',
    params: '',
    description: '围殴当前可围殴的所有玩家，随机从对方身上抢走一定数量的草。',
    details: [
      '仅限群聊使用，机械臂用户不能参与',
      '只能围殴生草结算时触发喜报的对象，每个对象仅能参与一次，不能围殴自己'
    ],
    tags: [{ text: '群聊', type: 'warning' }],
    category: '生草系统',
    subcategory: '用户交互'
  },
  {
    name: '草转让',
    params: 'qq=QQ号 kusa=草数',
    description: '将自己的草转让给指定玩家，需要通过QQ号指定接收者。',
    details: [
      '目标用户必须拥有生草账户',
      'kusa支持k/m/b后缀和逗号分隔数字'
    ],
    category: '生草系统',
    subcategory: '用户交互'
  },

  {
    name: '测G',
    params: '',
    description: '查看各校区当前G值及自己的G持仓。',
    category: '生草系统',
    subcategory: 'G市'
  },
  {
    name: 'G市帮助',
    params: '',
    description: '查看G市交易相关指令帮助。',
    category: '生草系统',
    subcategory: 'G市'
  },
  {
    name: '交易总结',
    params: '',
    description: '查看本周期的G市交易总结。',
    details: [
      '结算时间无法查询'
    ],
    category: '生草系统',
    subcategory: 'G市'
  },
  {
    name: '上期交易总结',
    params: '',
    description: '查看上一周期的G市交易总结。',
    details: [
      '结算时间无法查询'
    ],
    category: '生草系统',
    subcategory: 'G市'
  },
  {
    name: '交易记录',
    params: '',
    description: '查看本周期的G市交易记录，支持翻页浏览。',
    details: [
      '支持使用“下一页”“上一页”翻页'
    ],
    category: '生草系统',
    subcategory: 'G市'
  },
  {
    name: 'G买入',
    params: '<数量|all> <校区>[校区比例]',
    description: '买入指定校区的G，可用草兑换G。',
    details: [
      '数量可填具体数字或all（使用全部草）',
      '校区可填东/南/北/珠/深，可同时指定多个并附带比例',
      '示例：!G买入 100 东 ； !G买入 100 东2南1',
      '结算时间无法交易'
    ],
    category: '生草系统',
    subcategory: 'G市'
  },
  {
    name: 'G卖出',
    params: '<数量|all> <校区>[校区比例]',
    description: '卖出指定校区的G，兑换为草。',
    details: [
      '数量可填具体数字或all（卖出全部持仓）',
      '校区可填东/南/北/珠/深，可同时指定多个并附带比例',
      '示例：!G卖出 100 东 ； !G卖出 all 东',
      '卖出收取0.05%手续费；结算时间无法交易'
    ],
    category: '生草系统',
    subcategory: 'G市'
  },
  {
    name: 'G线图',
    params: '[校区]',
    description: '查看本周期G值走势图。',
    details: [
      '校区可选东/南/北/珠/深；不填则查看全部校区'
    ],
    category: '生草系统',
    subcategory: 'G市'
  },
  {
    name: '上期G线图',
    params: '[校区]',
    description: '查看上一周期的G值走势图。',
    details: [
      '校区可选东/南/北/珠/深；不填则查看全部校区'
    ],
    category: '生草系统',
    subcategory: 'G市'
  },

  {
    name: '每日产量',
    params: '',
    description: '查看自己的每日工业期望产量。',
    category: '生草系统',
    subcategory: '统计'
  },
  {
    name: 'KUSA_RANK',
    params: '',
    description: '查看草数量排行榜。',
    tags: [{ text: '消耗1个侦察凭证', type: 'warning' }],
    category: '生草系统',
    subcategory: '统计'
  },
  {
    name: 'FACTORY_RANK',
    params: '',
    description: '查看工厂数量排行榜。',
    tags: [{ text: '消耗1个侦察凭证', type: 'warning' }],
    category: '生草系统',
    subcategory: '统计'
  },
  {
    name: 'KUSA_ADV',
    params: '[userId]',
    description: '查看指定用户的草精统计详情，不传userId时查看自己。',
    details: [
      '消耗1个侦察凭证（超管免费）'
    ],
    tags: [{ text: '消耗1个侦察凭证', type: 'warning' }],
    category: '生草系统',
    subcategory: '统计'
  },
  {
    name: '草精排行榜',
    params: '',
    description: '查看总草精排行榜。',
    details: [
      '消耗10个侦察凭证（超管免费）',
      '仅统计拥有生草工业园区蓝图且90天内有活跃记录的用户'
    ],
    tags: [{ text: '消耗10个侦察凭证', type: 'warning' }],
    category: '生草系统',
    subcategory: '统计'
  },
  {
    name: '草精新星榜',
    params: '',
    description: '查看信息员等级不超过6的用户的草精新星排行榜。',
    details: [
      '消耗10个侦察凭证（超管免费）',
      '仅统计拥有生草工业园区蓝图且90天内有活跃记录的用户'
    ],
    tags: [{ text: '消耗10个侦察凭证', type: 'warning' }],
    category: '生草系统',
    subcategory: '统计'
  },
  {
    name: '生草打分榜',
    params: '[-self]',
    description: '查看单次生草最高记录排行榜。',
    details: [
      '消耗5个侦察凭证（超管免费）',
      '添加 -self 参数查看自己的排行，不添加则查看全服排行'
    ],
    tags: [{ text: '消耗5个侦察凭证', type: 'warning' }],
    category: '生草系统',
    subcategory: '统计'
  },
  {
    name: '草精打分榜',
    params: '[-self]',
    description: '查看单次生草草精最高记录排行榜。',
    details: [
      '消耗5个侦察凭证（超管免费）',
      '添加 -self 参数查看自己的排行，不添加则查看全服排行'
    ],
    tags: [{ text: '消耗5个侦察凭证', type: 'warning' }],
    category: '生草系统',
    subcategory: '统计'
  },

  {
    name: '抽奖',
    params: '[奖池名/等级名]',
    description: '从抽奖池中随机抽取一件物品。仅在允许抽奖的群组中可用，不支持私聊。',
    details: [
      '可指定奖池名或等级名（Easy/Normal/Hard/Lunatic），不填则从所有奖池随机抽取',
      '抽奖有概率被口球；持有量子护盾可降低概率，但每次抽奖会消耗1个',
      '持有骰子碎片时，抽到已有物品会自动重roll并消耗1个碎片'
    ],
    tags: [{ text: '群聊限定', type: 'warning' }],
    category: '抽奖系统',
    subcategory: '基础指令'
  },
  {
    name: '十连抽',
    params: '[等级名/奖池名]',
    description: '消耗一张十连券进行十连抽，一次获得10件物品。根据指定的等级消耗不同类型的十连券。',
    details: [
      '可指定等级名或奖池名，不填等级默认Easy',
      'Easy/Normal/Hard/Lunatic分别消耗十连券/高级十连券/特级十连券/天琴十连券',
      '抽出的物品等级不低于所指定等级'
    ],
    tags: [{ text: '群聊限定', type: 'warning' }, { text: '消耗十连券', type: 'danger' }],
    category: '抽奖系统',
    subcategory: '基础指令'
  },
  {
    name: '物品仓库',
    params: '[等级名/奖池名]',
    description: '查看自己拥有的抽奖物品。',
    details: [
      '可按等级名或奖池名筛选，支持翻页'
    ],
    tags: [{ text: '支持翻页', type: 'info' }],
    category: '抽奖系统',
    subcategory: '基础指令'
  },
  {
    name: '物品详情',
    params: '物品名',
    description: '查看指定抽奖物品的详细信息。',
    details: [
      '生草系统物品请使用“查询”指令'
    ],
    category: '抽奖系统',
    subcategory: '基础指令'
  },
  {
    name: '物品搜索',
    params: '关键词',
    description: '按关键词模糊搜索抽奖物品。',
    details: [
      '结果较多时支持翻页'
    ],
    tags: [{ text: '支持翻页', type: 'info' }],
    category: '抽奖系统',
    subcategory: '基础指令'
  },
  {
    name: '奖池列表',
    aliases: ['物品池列表'],
    params: '',
    description: '查看当前抽奖系统中所有可用的奖池名称列表。',
    category: '抽奖系统',
    subcategory: '基础指令'
  },
  {
    name: '最新物品',
    params: '',
    description: '查看抽奖系统最新添加的5件物品。',
    details: [
      '每次使用消耗1个侦察凭证'
    ],
    tags: [{ text: '消耗1个侦察凭证', type: 'warning' }],
    category: '抽奖系统',
    subcategory: '基础指令'
  },

  {
    name: '添加-Easy',
    aliases: ['物品添加-Easy'],
    params: '物品名[:物品简介]',
    description: '添加一件Easy稀有度的自制物品到抽奖池，消耗1000草。',
    details: [
      '参数格式：物品名 或 物品名:物品简介，冒号支持中英文',
      '物品名最长32字，简介最长1024字',
      '同名物品不可重复添加，提交后会进行内容审核'
    ],
    tags: [{ text: '消耗1000草', type: 'danger' }],
    category: '抽奖系统',
    subcategory: '自制物品'
  },
  {
    name: '添加-Normal',
    aliases: ['物品添加-Normal'],
    params: '物品名[:物品简介]',
    description: '添加一件Normal稀有度的自制物品到抽奖池，消耗8000草。',
    details: [
      '参数格式：物品名 或 物品名:物品简介，冒号支持中英文',
      '物品名最长32字，简介最长1024字',
      '同名物品不可重复添加，提交后会进行内容审核'
    ],
    tags: [{ text: '消耗8000草', type: 'danger' }],
    category: '抽奖系统',
    subcategory: '自制物品'
  },
  {
    name: '添加-Hard',
    aliases: ['物品添加-Hard'],
    params: '物品名[:物品简介]',
    description: '添加一件Hard稀有度的自制物品到抽奖池，消耗64000草。',
    details: [
      '参数格式：物品名 或 物品名:物品简介，冒号支持中英文',
      '物品名最长32字，简介最长1024字',
      '同名物品不可重复添加，提交后会进行内容审核'
    ],
    tags: [{ text: '消耗64000草', type: 'danger' }],
    category: '抽奖系统',
    subcategory: '自制物品'
  },
  {
    name: '添加-Lunatic',
    aliases: ['物品添加-Lunatic'],
    params: '物品名[:物品简介]',
    description: '添加一件Lunatic稀有度的自制物品到抽奖池，消耗512000草。',
    details: [
      '参数格式：物品名 或 物品名:物品简介，冒号支持中英文',
      '物品名最长32字，简介最长1024字',
      '同名物品不可重复添加，提交后会进行内容审核'
    ],
    tags: [{ text: '消耗512000草', type: 'danger' }],
    category: '抽奖系统',
    subcategory: '自制物品'
  },
  {
    name: '自制物品列表',
    params: '[等级名/奖池名]',
    description: '查看自己添加的自制物品。',
    details: [
      '可按等级名或奖池名筛选，支持翻页'
    ],
    tags: [{ text: '支持翻页', type: 'info' }],
    category: '抽奖系统',
    subcategory: '自制物品'
  },
  {
    name: '物品修改',
    params: '物品名:新物品简介',
    description: '修改自己创建的抽奖物品简介。',
    details: [
      '参数格式：物品名:新简介，冒号支持中英文',
      '仅物品作者可修改，修改内容需经审核'
    ],
    category: '抽奖系统',
    subcategory: '自制物品'
  },
  {
    name: '物品删除',
    params: '物品名',
    description: '删除自己创建的抽奖物品，仅作者可删除且不可逆。',
    category: '抽奖系统',
    subcategory: '自制物品'
  },

  {
    name: '说点怪话',
    params: '[文本]',
    description: '随机回复一条怪话，可附带文本作为上下文。',
    tags: [{ text: '群聊', type: 'warning' }],
    category: '群聊互动',
    subcategory: '怪话'
  },
  {
    name: '说些怪话',
    params: '[文本]',
    description: '随机回复三条怪话，可附带文本作为上下文。',
    tags: [{ text: '群聊', type: 'warning' }],
    category: '群聊互动',
    subcategory: '怪话'
  },
  {
    name: '话怪点说',
    params: '',
    description: '将一条怪话的文字顺序反转后输出。',
    tags: [{ text: '群聊', type: 'warning' }],
    category: '群聊互动',
    subcategory: '怪话'
  },
  {
    name: '说话怪点',
    aliases: ['怪点说话'],
    params: '',
    description: '将一条怪话的文字顺序打乱后输出。',
    tags: [{ text: '群聊', type: 'warning' }],
    category: '群聊互动',
    subcategory: '怪话'
  },
  {
    name: '#怪话',
    params: '',
    description: '回复一条纯文本消息，获取对应的怪话回复。',
    tags: [{ text: '回复触发', type: 'info' }, { text: '群聊', type: 'warning' }],
    category: '群聊互动',
    subcategory: '怪话'
  },

  {
    name: '晚安',
    params: '',
    description: '随机获得一个大口球（群内禁言），仅在管理员授权群中生效。',
    tags: [{ text: '群聊', type: 'warning' }],
    category: '群聊互动',
    subcategory: '口球与睡眠'
  },
  {
    name: '午睡',
    params: '',
    description: '随机获得一个中型口球（群内禁言），仅在管理员授权群中生效。',
    tags: [{ text: '群聊', type: 'warning' }],
    category: '群聊互动',
    subcategory: '口球与睡眠'
  },
  {
    name: '醒了',
    params: '',
    description: '随机获得一个中型口球（群内禁言），仅在管理员授权群中生效。',
    tags: [{ text: '群聊', type: 'warning' }],
    category: '群聊互动',
    subcategory: '口球与睡眠'
  },
  {
    name: '口球',
    params: '@成员 sec=秒数（或 qq=QQ号 sec=秒数）',
    description: '消耗草（1草/秒）给指定用户设置口球（群内禁言）。sec=0时为解除口球。',
    details: [
      '每1秒消耗1草，sec=0时解除禁言且不消耗草',
      'QQ官方机器人端必须用@成员指定目标；OneBot端支持@成员或qq=QQ号'
    ],
    tags: [{ text: '群聊', type: 'warning' }],
    category: '群聊互动',
    subcategory: '口球与睡眠'
  },

  {
    name: 'rolllj',
    params: '',
    description: '从罗俊图库中随机获取一张艺术处理过的罗俊图片。',
    tags: [{ text: '群聊', type: 'warning' }],
    category: '群聊互动',
    subcategory: '图库'
  },
  {
    name: 'rollpurelj',
    params: '',
    description: '从纯净罗俊图库中随机获取一张未经艺术处理的罗俊原图。',
    tags: [{ text: '群聊', type: 'warning' }],
    category: '群聊互动',
    subcategory: '图库'
  },
  {
    name: 'rollzh5',
    params: '',
    description: '从zh5图库中随机获取一张图片。',
    tags: [{ text: '群聊', type: 'warning' }],
    category: '群聊互动',
    subcategory: '图库'
  },
  {
    name: 'rolltd',
    params: '',
    description: '从土豆图库中随机获取一张图片。',
    tags: [{ text: '群聊', type: 'warning' }],
    category: '群聊互动',
    subcategory: '图库'
  },
  {
    name: 'rolljdm',
    aliases: ['rollzdm', 'rollmd'],
    params: '',
    description: '从俊达萌图库中随机获取一张图片。',
    tags: [{ text: '群聊', type: 'warning' }],
    category: '群聊互动',
    subcategory: '图库'
  },
  {
    name: 'rollpurejdm',
    aliases: ['rollpurezdm', 'rollpuremd'],
    params: '',
    description: '从俊达萌美图图库中随机获取一张图片。',
    tags: [{ text: '群聊', type: 'warning' }],
    category: '群聊互动',
    subcategory: '图库'
  },
  {
    name: 'rollmmc',
    aliases: ['rolllg'],
    params: '',
    description: '从猫猫虫图库中随机获取一张图片。',
    tags: [{ text: '群聊', type: 'warning' }],
    category: '群聊互动',
    subcategory: '图库'
  },
  {
    name: 'rollgm',
    params: '',
    description: '从怪猫图库中随机获取一张图片。',
    tags: [{ text: '群聊', type: 'warning' }],
    category: '群聊互动',
    subcategory: '图库'
  },
  {
    name: 'roll251',
    params: '',
    description: '从251图库中随机获取一张图片。',
    tags: [{ text: '群聊', type: 'warning' }],
    category: '群聊互动',
    subcategory: '图库'
  },
  {
    name: 'rollxb',
    params: '',
    description: '从西八兔图库中随机获取一张图片。',
    tags: [{ text: '群聊', type: 'warning' }],
    category: '群聊互动',
    subcategory: '图库'
  },
  {
    name: 'rollnczw',
    aliases: ['rollhorou'],
    params: '',
    description: '从鸟澄珠乌图库中随机获取一张图片。',
    tags: [{ text: '群聊', type: 'warning' }],
    category: '群聊互动',
    subcategory: '图库'
  },
  {
    name: 'rollfumo',
    params: '',
    description: '从fumo图库中随机获取一张图片。',
    tags: [{ text: '群聊', type: 'warning' }],
    category: '群聊互动',
    subcategory: '图库'
  },
  {
    name: 'rollds',
    params: '',
    description: '从deepseek图库中随机获取一张图片。',
    tags: [{ text: '群聊', type: 'warning' }],
    category: '群聊互动',
    subcategory: '图库'
  },
  {
    name: 'rollsuku',
    aliases: ['rollbzq'],
    params: '',
    description: '从白泽球图库中随机获取一张图片。',
    tags: [{ text: '群聊', type: 'warning' }],
    category: '群聊互动',
    subcategory: '图库'
  },
  {
    name: 'rollgj',
    aliases: ['roll🐔', 'roll🐦'],
    params: '',
    description: '从怪鸡图库中随机获取一张图片。',
    tags: [{ text: '群聊', type: 'warning' }],
    category: '群聊互动',
    subcategory: '图库'
  },
  {
    name: 'rollss',
    aliases: ['rollmarisa'],
    params: '',
    description: '从魔理沙图库中随机获取一张图片。',
    tags: [{ text: '群聊', type: 'warning' }],
    category: '群聊互动',
    subcategory: '图库'
  },
  {
    name: 'rolllist',
    params: '',
    description: '查看所有图库列表及其对应的随机获取指令。',
    tags: [{ text: '群聊', type: 'warning' }],
    category: '群聊互动',
    subcategory: '图库'
  },
  {
    name: 'commitpic',
    params: '[图片]',
    description: '向图库上传图片，图片将进入待分类目录等待管理员分类。',
    details: [
      '可直接附带图片发送，也可先发指令后在后续消息中上传图片',
      '需管理员分类后才会进入正式图库',
      'QQ官方机器人账号需先完成身份绑定（!绑定）才能上传'
    ],
    tags: [{ text: '群聊', type: 'warning' }],
    category: '群聊互动',
    subcategory: '图库'
  },
  {
    name: '#commitpic',
    params: '',
    description: '回复一张图片消息，快速将该图片上传到待分类目录。',
    details: [
      '回复图片消息并输入 #commitpic；多张图片只上传第一张',
      '需管理员分类后才会进入正式图库',
      'QQ官方机器人账号需先完成身份绑定（!绑定）才能上传'
    ],
    tags: [{ text: '回复触发', type: 'info' }, { text: '群聊', type: 'warning' }],
    category: '群聊互动',
    subcategory: '图库'
  },

  {
    name: 'rollwife',
    params: '',
    description: '从本群群友列表中随机选出一位作为老婆。',
    tags: [{ text: '群聊', type: 'warning' }],
    category: '群聊互动',
    subcategory: '其他互动'
  },
  {
    name: '爆柠檬',
    params: '',
    description: '发送一个柠檬emoji。',
    category: '群聊互动',
    subcategory: '其他互动'
  },
  {
    name: '#nsfw',
    params: '',
    description: '检测回复的图片是否包含NSFW内容。',
    details: [
      '仅支持回复图片使用，部分群聊有使用冷却',
      '回复他人图片时可能触发黑暗决斗：失败方会被口球（仅 OneBot 端）'
    ],
    tags: [{ text: '回复触发', type: 'info' }, { text: '群聊', type: 'warning' }],
    category: '群聊互动',
    subcategory: '其他互动'
  },
  {
    name: '#nailong',
    params: '',
    description: '检测回复图片的奶龙指数。',
    details: [
      '仅支持回复图片使用，部分群聊有使用冷却',
      '回复他人图片时可能触发奶龙决斗：失败方会被口球（仅 OneBot 端）'
    ],
    tags: [{ text: '回复触发', type: 'info' }, { text: '群聊', type: 'warning' }],
    category: '群聊互动',
    subcategory: '其他互动'
  },

  {
    name: '我的身份',
    params: '',
    description: '查看当前账号的身份绑定状态。',
    category: '实用功能',
    subcategory: '身份'
  },
  {
    name: '绑定',
    params: '<QQ号>',
    description: '在官方 Bot 端把当前账号与指定 QQ 号绑定，由超级管理员确认。',
    details: [
      '仅官方 Bot 端可用，需在指定认证群中发起',
      '格式：!绑定 QQ号，QQ号为5~12位数字',
      'NapCat端无需绑定'
    ],
    tags: [{ text: '官方 Bot', type: 'info' }],
    category: '实用功能',
    subcategory: '身份'
  },
  {
    name: '群映射',
    params: '[QQ群号]',
    description: '将当前官方群映射为指定 QQ 群号，仅超级管理员可用。',
    details: [
      '仅群聊中可用；不填参数时查询本群映射状态',
      '官方Bot端使用 !群映射 QQ群号 建立映射；NapCat端仅可查询'
    ],
    tags: [{ text: '需超级管理员', type: 'warning' }],
    category: '实用功能',
    subcategory: '身份'
  },
  {
    name: '生成token',
    params: '[用户ID或QQ号]',
    description: '生成或重置 Web 端登录 token。',
    details: [
      '仅私聊可用',
      '不填参数为自己生成，超级管理员可指定用户ID或QQ号代他人生成',
      '需要先完成身份绑定；已有token会被覆盖，请妥善保管'
    ],
    tags: [{ text: '仅私聊', type: 'warning' }],
    category: '实用功能',
    subcategory: '身份'
  },
  {
    name: '查看token',
    aliases: ['查询token'],
    params: '',
    description: '查看当前账号的 Web 端登录 token。',
    details: [
      '仅私聊可用，需要先完成身份绑定'
    ],
    tags: [{ text: '仅私聊', type: 'warning' }],
    category: '实用功能',
    subcategory: '身份'
  },
  {
    name: 'roll',
    params: 'XdY 或 XdY-Z',
    description: '掷骰子，返回骰子点数之和。',
    details: [
      '格式XdY：投X个1~Y面的骰子；XdY-Z：投X个Y~Z面的骰子，X为1~4位数字，Y/Z为1~12位数字'
    ],
    category: '实用功能',
    subcategory: 'Roll点'
  },
  {
    name: 'rollx',
    params: 'XdY 或 XdY-Z',
    description: '掷骰子（详细模式），返回每次骰子结果及总和。',
    details: [
      '与roll类似，会列出每次骰子的点数；X为1~9的单个数字'
    ],
    category: '实用功能',
    subcategory: 'Roll点'
  },
  {
    name: 'rollf',
    params: 'XdY 或 XdY-Z',
    description: '掷浮点数骰子，返回带2位小数的结果。',
    details: [
      '支持小数面数，最小值为0（而非1）'
    ],
    category: '实用功能',
    subcategory: 'Roll点'
  },
  {
    name: '选择',
    params: '选项1 选项2 选项3 ...',
    description: '从给定选项中随机选择一个。同一天同一用户相同选项结果不变。',
    details: [
      '选项之间用空格分隔，例如：!选择 火锅 烧烤 麻辣烫'
    ],
    category: '实用功能',
    subcategory: 'Roll点'
  },
  {
    name: '判断',
    params: '判断内容',
    description: '对输入内容进行是/否判断。同一天同一用户相同问题结果不变。',
    category: '实用功能',
    subcategory: 'Roll点'
  },

  {
    name: '起卦',
    params: '[问题或关键词]',
    description: '周易占卜，通过掷币法生成卦象。',
    details: [
      '可附带问题或关键词（不超过100字）',
      '起卦后可使用 !解卦 获取AI解析'
    ],
    category: '实用功能',
    subcategory: '占卜'
  },
  {
    name: '解卦',
    params: '',
    description: '使用AI对最近的起卦结果进行解卦。每日限10次。',
    details: [
      '需先使用 !起卦 进行占卜',
      '解卦内容由AI生成，仅供参考'
    ],
    category: '实用功能',
    subcategory: '占卜'
  },

  {
    name: '公告',
    params: '',
    description: '查看Bot公告信息。',
    category: '实用功能',
    subcategory: '信息查询'
  },
  {
    name: 'news',
    params: '',
    description: '获取每日新闻简报图片。',
    category: '实用功能',
    subcategory: '信息查询'
  },
  {
    name: '台风',
    params: '[prev 或 prevN]',
    description: '查询中央气象台台风信息。',
    category: '实用功能',
    subcategory: '信息查询'
  },
  {
    name: '雷达回波',
    aliases: ['雷达'],
    params: '<地区> [-gif]',
    description: '查询气象雷达回波图，支持生成动态GIF。',
    details: [
      '需指定地区或站点，如全国、广州、深圳',
      '添加 -gif 可生成过去1小时的动态回波图'
    ],
    category: '实用功能',
    subcategory: '信息查询'
  },
  {
    name: '降雨',
    aliases: ['降水'],
    params: '',
    description: '查询中山大学各校区未来6小时降雨预报。',
    category: '实用功能',
    subcategory: '信息查询'
  },
  {
    name: '地震',
    params: '[地点] [震级下限]',
    description: '查询中国地震台网最新地震信息，支持按地点和震级筛选。',
    details: [
      '可输入震级下限筛选，如 !地震 5',
      '可输入地点筛选，如 !地震 四川；地点和震级可组合：!地震 成都 5'
    ],
    category: '实用功能',
    subcategory: '信息查询'
  },
  {
    name: '校园网',
    params: '',
    description: '查看中山大学校园网最新公告。',
    category: '实用功能',
    subcategory: '信息查询'
  },
  {
    name: 'THANKS',
    params: '[年份/ALL]',
    description: '查看为除草器提供捐助的信息和排行榜。',
    details: [
      '可选年份（2020-2099）或 ALL；不填时默认本年度'
    ],
    category: '实用功能',
    subcategory: '信息查询'
  },
  {
    name: '捐助记录',
    aliases: ['捐赠记录'],
    params: '',
    description: '查看个人的所有捐助记录。',
    category: '实用功能',
    subcategory: '信息查询'
  },
  {
    name: '往鲸喂',
    params: '金额',
    description: '向除草器的DeepSeek API账户充值，确认后生成微信付款码，到账后自动计入捐助记录。',
    details: [
      '金额必填，范围1-200元',
      '发送后需回复y确认，确认后生成付款码，付款码15分钟内有效',
      '到账后自动计入捐助记录，累计满20元、200元会发放对应称号',
      '真实付款，请量力而行；投喂不会解锁进阶Chat功能',
      '官机未绑定账号时需先完成身份绑定'
    ],
    tags: [{ text: '真实付款', type: 'warning' }],
    category: '实用功能',
    subcategory: '信息查询'
  },

  {
    name: '搜图',
    aliases: ['picsearch'],
    params: '[图片]',
    description: '搜索相似图片及来源。',
    details: [
      '可直接附带图片发送，也可先发送指令再在后续消息中上传图片',
      '可回复搜索结果并输入编号提取原图链接'
    ],
    category: '实用功能',
    subcategory: '图片搜索'
  },
  {
    name: '#搜图',
    aliases: ['#picsearch'],
    params: '',
    description: '回复一张图片，搜索相似图片及来源。',
    details: [
      '回复图片消息并输入 #搜图 或 #picsearch',
      '可回复搜索结果并输入编号提取原图链接'
    ],
    tags: [{ text: '回复触发', type: 'info' }],
    category: '实用功能',
    subcategory: '图片搜索'
  },
  {
    name: '#picurl',
    aliases: ['#url'],
    params: '',
    description: '回复图片消息提取其原始URL。',
    tags: [{ text: '回复触发', type: 'info' }],
    category: '实用功能',
    subcategory: '图片搜索'
  },

  {
    name: 'music',
    params: '搜索关键词',
    description: '搜索网易云音乐歌曲。',
    category: '实用功能',
    subcategory: '其他'
  },
  {
    name: '点餐',
    aliases: ['saizeriya'],
    params: '预算 或 最低预算-最高预算',
    description: '根据预算随机生成萨莉亚点餐方案。',
    details: [
      '输入单个数字表示固定预算，如 !点餐 50；输入范围表示预算区间，如 !点餐 30-50',
      '预算上限为500元'
    ],
    category: '实用功能',
    subcategory: '其他'
  },
  {
    name: 'timestamp',
    params: '',
    description: '获取当前时间的Unix时间戳。',
    category: '实用功能',
    subcategory: '其他'
  },

  {
    name: 'chat',
    params: '对话内容',
    description: '开启新对话，使用当前角色和模型与AI对话。',
    details: [
      '群聊中无需额外权限即可使用，私聊需要私聊权限',
      '支持联网搜索和读取链接',
      '每日有 token 用量限制，超出后无法使用'
    ],
    category: 'ChatBot',
    subcategory: '基础对话'
  },
  {
    name: '#chat',
    params: '',
    description: '回复一条消息，开始新对话。',
    details: [
      '回复内容输入 #chat，被回复消息支持文本或图片',
      '支持联网搜索和读取链接'
    ],
    tags: [{ text: '回复触发', type: 'info' }],
    category: 'ChatBot',
    subcategory: '基础对话'
  },
  {
    name: 'chatn',
    params: '对话内容',
    description: '开启新对话，无视当前角色设定，使用默认角色进行对话。',
    details: [
      '群聊中无需额外权限即可使用，私聊需要私聊权限',
      '支持联网搜索和读取链接'
    ],
    category: 'ChatBot',
    subcategory: '基础对话'
  },
  {
    name: '#chatn',
    params: '',
    description: '回复一条消息，用该消息内容开启新对话（使用默认角色）。',
    details: [
      '回复内容输入 #chatn，被回复消息支持文本或图片',
      '支持联网搜索和读取链接'
    ],
    tags: [{ text: '回复触发', type: 'info' }],
    category: 'ChatBot',
    subcategory: '基础对话'
  },
  {
    name: 'chatc',
    params: '对话内容',
    description: '继续上一轮对话，在当前对话历史中追加消息。',
    details: [
      '支持联网搜索和读取链接'
    ],
    category: 'ChatBot',
    subcategory: '基础对话'
  },
  {
    name: 'chatb',
    params: '',
    description: '撤回最后一轮对话（包括用户消息和AI回复）。',
    category: 'ChatBot',
    subcategory: '基础对话'
  },
  {
    name: 'chatr',
    params: '[新内容]',
    description: '撤回最后一轮对话并重新生成回复。',
    details: [
      '不填新内容时重新生成上一条消息，填写则使用新内容重新生成',
      '支持联网搜索和读取链接'
    ],
    category: 'ChatBot',
    subcategory: '基础对话'
  },
  {
    name: 'chat_help',
    params: '',
    description: '查看 ChatBot 对话功能的帮助信息。',
    category: 'ChatBot',
    subcategory: '基础对话'
  },

  {
    name: 'role_update',
    params: '[-p] 角色名称[:角色描述]',
    description: '新增或更新角色描述信息。添加 -p 或 -public 前缀可将角色设为公共角色。',
    details: [
      '角色格式：[-p] 角色名称[:角色描述]，冒号支持中英文',
      '添加 -p 或 -public 可设为公共角色',
      '需要角色权限（allowRole）'
    ],
    tags: [{ text: '需角色权限', type: 'warning' }],
    category: 'ChatBot',
    subcategory: '角色设定'
  },
  {
    name: 'role_delete',
    params: '角色名称',
    description: '删除指定角色。只能删除自己创建的角色。',
    details: [
      '需要角色权限（allowRole）',
      '删除角色后，正在使用该角色的用户会被切换回默认角色'
    ],
    tags: [{ text: '需角色权限', type: 'warning' }],
    category: 'ChatBot',
    subcategory: '角色设定'
  },
  {
    name: 'role_detail',
    params: '角色名称',
    description: '查看指定角色的描述信息。只能查看自己创建的角色或公共角色。',
    tags: [{ text: '需角色权限', type: 'warning' }],
    category: 'ChatBot',
    subcategory: '角色设定'
  },
  {
    name: 'role_change',
    params: '[角色名称]',
    description: '切换当前使用的角色。不提供角色名称时切换到默认角色。',
    details: [
      '可切换到自己创建的角色或公共角色',
      '需要角色权限（allowRole）'
    ],
    tags: [{ text: '需角色权限', type: 'warning' }],
    category: 'ChatBot',
    subcategory: '角色设定'
  },

  {
    name: 'model_change',
    params: '[模型名称]',
    description: '切换对话使用的语言模型。不提供参数时默认切换到 deepseek-flash。',
    details: [
      '预设模型：deepseek-flash（默认）、lzusa（需进阶模型权限）',
      '也可输入自定义模型名称，但可能无法正常调用'
    ],
    category: 'ChatBot',
    subcategory: '模型与存档'
  },
  {
    name: 'chat_save',
    aliases: ['save_conversation'],
    params: '[存档名称]',
    description: '手动保存当前对话记录。',
    category: 'ChatBot',
    subcategory: '模型与存档'
  },
  {
    name: 'chat_load',
    aliases: ['load_conversation'],
    params: '[序号]',
    description: '加载已保存的对话记录。',
    details: [
      '不填序号时查看可加载的存档列表；填写序号加载对应存档并替换当前对话'
    ],
    category: 'ChatBot',
    subcategory: '模型与存档'
  },
  {
    name: 'chat_user',
    params: '',
    description: '查看当前用户的 ChatBot 权限和使用信息。',
    category: 'ChatBot',
    subcategory: '模型与存档'
  },

  {
    name: 'help',
    params: '',
    description: '查看除草器功能说明。',
    category: '杂项',
    subcategory: '杂项'
  },
  {
    name: '生草系统',
    params: '',
    description: '查看生草系统指令帮助。',
    category: '杂项',
    subcategory: '杂项'
  },
  {
    name: '提交工单',
    params: '标题[:详情]',
    description: '向开发者提交工单反馈问题或建议。',
    details: [
      '使用冒号（中英文均可）分隔标题和详情',
      '标题最多128字，详情最多1024字',
      '至少需要提供标题'
    ],
    category: '杂项',
    subcategory: '杂项'
  },
  {
    name: '下一页',
    aliases: ['next', 'n'],
    params: '',
    description: '在分页内容中翻到下一页。适用于所有支持分页的功能。',
    category: '杂项',
    subcategory: '杂项'
  },
  {
    name: '上一页',
    aliases: ['prev', 'p', 'previous'],
    params: '',
    description: '在分页内容中翻到上一页。适用于所有支持分页的功能。',
    category: '杂项',
    subcategory: '杂项'
  }
]

export const categories = [
  { name: '生草系统', subcategories: ['生草', '仓库与能力', '商店与道具', '用户交互', 'G市', '统计'] },
  { name: '抽奖系统', subcategories: ['基础指令', '自制物品'] },
  { name: '群聊互动', subcategories: ['怪话', '口球与睡眠', '图库', '其他互动'] },
  { name: '实用功能', subcategories: ['Roll点', '占卜', '信息查询', '图片搜索', '身份', '其他'] },
  { name: 'ChatBot', subcategories: ['基础对话', '角色设定', '模型与存档'] },
  { name: '杂项', subcategories: ['杂项'] }
]
