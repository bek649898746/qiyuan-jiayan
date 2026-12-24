# -*- coding: utf-8 -*-
"""mech_depth_census —— 291 项机制特性深度普查（2026-12-19 goal: 所有权级深度）。

口径（可复算）：
  D1 真实现：manual/机制特性实现表.md 状态 ✅ 且非「定案」
  D2 双边锚：至少 1 个正锚（@EXPECTED out:/_ok）且 1 个负锚（@EXPECTED err:/_neg）
  D3 anchor breadth：命中该机制的锚文件数（精确语义关键词 + 显式 #N 机制号引用；禁止只靠通用词）
  D4 狗粮：剥注释/字符串（状态机，非朴素正则）后的编译器仓主源实现代码区
            （qcc_zh.jy 前端 + srclib/qcc_rt.c 运行时 + srclib/jyld.c 链接器）
            命中机制实现标识符（DOG_KW；逐词校验在剥离代码中真实存在，非诊断字符串关键词）
  D5 语义验证：由各机制专项锚/语义锚实跑结果逐项登记（见 --semantic 由外部汇总）
用法:
  python -X utf8 scripts/mech_depth_census.py [--out <tsv>] [--map-out <tsv>] [--write-keywords <tsv>]
"""
import argparse, collections, io, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MANUAL = os.path.join(ROOT, 'manual', '机制特性实现表.md')
SRCS = [os.path.join(ROOT, 'srclib_jiayan', 'qcc_zh.jy'),
        os.path.join(ROOT, 'srclib', 'qcc_rt.c'),
        os.path.join(ROOT, 'srclib', 'jyld.c')]  # 编译器仓主源实现：前端 + 运行时 + 链接器
ANCDIR = os.path.join(ROOT, 'scripts')
sys.stdout.reconfigure(encoding='utf-8', errors='replace')

# curated aliases: name substring -> extra keywords
SYN = [
 ('所有权',['own','ownership']),('借用',['borrow']),('移动',['move','moved']),('生命周期',['lifetime']),
 ('析构',['dtor','destruct','typedrop']),('拷贝',['copy']),('引用计数',['rc','refcount']),('原子引用计数',['arc']),
 ('内部可变性',['cell','refcell']),('悬垂',['dangling']),('再借用',['reborrow']),('别名规则',['alias']),
 ('固定',['pin']),('自引用',['selfref']),('作用域守卫',['scope','guard']),('显式丢弃',['discard']),('泄漏',['forget']),
 ('NLL',['nll']),('省略',['elision']),('子类型化',['subtype']),('协变',['variance','covariant']),('两阶段',['two','phase']),
 ('借用迁移',['borrow_move']),('闭包',['closure']),('借用分裂',['split']),('切片分裂',['split']),('生命周期约束',['outlives']),
 ('借用返回值',['retborrow']),('借用冲突',['conflict']),('栈借用',['stacked']),
 ('协程',['coro','coroutine']),('通道',['chan','channel']),('原子操作',['atomic']),('内存序',['memory_order']),
 ('线程',['thread']),('异步',['async']),('actor',['actor']),('await',['await']),('内存屏障',['fence','barrier']),
 ('条件变量',['condvar']),('读写锁',['rwlock']),('select',['select']),('结构化并发',['struct_concur']),
 ('无锁',['lockfree']),('互斥锁',['mutex']),('信号量',['semaphore']),('自旋锁',['spinlock']),('屏障',['barrier']),
 ('futex',['futex']),('线程池',['threadpool']),('工作窃取',['worksteal']),('任务并行',['fork']),
 ('SIMD',['simd']),('数据并行',['simd','向量加','vector']),('纤程',['fiber']),('事件循环',['evloop','eventloop']),
 ('定时器',['timer']),('取消',['cancel']),('背压',['backpressure']),('消息传递',['msg']),('Send',['send']),
 ('手动内存',['malloc','free']),('错误链',['errchain','err_chain']),('错误处理',['err_union']),('确定性',['deterministic']),
 ('隐式转换',['implicit']),('可空',['nullable']),('编译期执行',['comptime','ctfe']),('部分求值',['comptime']),
 ('溢出',['overflow','ovf']),('初始化',['init']),('GC',['gc']),('restrict',['restrict']),('断言',['assert']),
 ('错误类型',['errt']),('上下文',['context']),('重试',['retry']),('哨兵',[]),('错误传播',['tryprop','try_propagate']),
 ('panic',['panic']),('abort',['abort']),('错误分类',['errclass']),('浮点确定性',['fpdet']),('布局确定性',['layout']),
 ('哈希确定性',['hash']),('类型相等',['typeeq','判类']),('泛型',['generic']),('ADT',['adt']),('模式匹配',['match','pat']),
 ('哈希确定性',['hash','fingerprint','契约哈希','契约指纹']),('存在类型',['exist','existence','impl_trait']),
 ('穷尽',['exhaust']),('Option',['option']),('Result',['result']),('区间类型',['range_type']),('类型推断',['infer']),
 ('约束',['bounds','constraint']),('类型别名',['alias']),('枚举',['enum']),('递归类型',['recursive']),('转换',['cast','conv']),
 ('类型类',['specialization','specialize']),('线性类型',['linear']),('依赖类型',['dep_type']),('GADT',['gadt']),
 ('关联类型',['assoc']),('GAT',['gat']),('trait',['trait','impl_trait']),('继承',['inherit']),('默认类型',['default_type']),
 ('HKT',['hkt']),('行多态',['rowpoly']),('存在类型',['exist']),('细化',['refine']),('交集',['intersection']),
 ('联合类型',['uniontype']),('名义子类型',['subtype']),('类型级函数',['typefun']),('kind',['kind']),('归纳',['coind']),
 ('可反驳',['refutable']),('or 模式',['orpat','or_pat']),('守卫模式',['guard']),('嵌套模式',['nest']),
 ('绑定模式',['bindat','bind']),('通配符',['wildcard']),('类型测试',['typetest']),('引用模式',['ref']),
 ('可变模式',['mut']),('解构',['destructure','decon']),('冗余',['unreach','mcf']),('切片模式',['slice']),
 ('区间模式',['rangepat']),('defer',['defer']),('异常',['exception','exc']),('生成器',['gen']),('守卫条件',['guard']),
 ('多返回值',['multi_ret']),('尾调用',['tco']),('switch',['switch']),('递归保护',['recurse']),
 ('循环标签',['label','goto']),('if-let',['if_let']),('finally',['finally']),('具名 break',['break']),('迭代器',['iter']),
 ('反射',['reflect']),('宏',['macro']),('卫生',['hygiene']),('concepts',['concepts']),('CTFE',['ctfe']),
 ('模板',['template']),('过程宏',['proc_macro']),('注解',['annot','attribute']),('代码生成',['codegen']),('可变参数',['vararg']),
 ('编译期断言',['static_assert']),('类型级',['typelevel']),('声明宏',['macro_rules']),('宏重载',['macroovl']),
 ('宏递归',['macrorec','macro_rec']),('宏展开',['macro_expand']),('宏导入',['macro_import']),('const 泛型',['constgen']),
 ('编译期分配',['const_alloc']),('编译期哈希',['const_hash']),('超级编译',['supercompile']),
 ('源码位置',['location']),('doctest',['doctest']),
 ('单继承',['inherit']),('接口',['iface','interface']),('动态多态',['vtable']),('静态分发',['specialization','dispatch']),
 ('封装',['private','visibility']),('虚函数',['virtual']),('抽象类',['abstract']),('默认方法',['default']),('委托',['delegate']),
 ('mixin',['mixin']),('扩展方法',['extmethod']),('方法重载',['overload']),('构造',['ctor']),('虚析构',['virtual_dtor']),
 ('密封',['sealed']),
 ('纯函数',['pure']),('不可变性',['const','immutable']),('高阶',['hof']),('柯里化',['curry']),
 ('部分应用',['partial_apply']),('函数组合',['pipe']),('内建迭代',['iter']),('惰性',['lazy']),('代数效应',['effect']),
 ('效应',['effect']),('Maybe',['maybe','nullable']),('数据流',['dataflow','ssa']),('声明式',['declarative']),
 ('列表推导',['listcomp','yield']),('多子句',['clause']),
 ('Arena',['arena']),('alloca',['alloca']),('内存池',['pool']),('对齐',['align']),('泄漏检测',['leak']),
 ('内存安全',['bounds','safety']),('COW',['cow']),('mmap',['mmap']),('repr',['repr']),('字段重排',['reorder']),
 ('位域',['bitfield']),('联合显式',['union']),('零大小',['zst']),('零拷贝',['zerocopy']),('胖指针',['fatptr']),
 ('布局查询',['offsetof','sizeof']),('缓存行',['cacheline']),
 ('C ABI',['abi']),('链接模型',['link']),('外部库',['extern','bind']),('符号可见',['visibility']),('导出表',['export']),
 ('C++',['cpp']),('动态库',['dynload','dlopen','loadlibrary']),('调用约定',['conv247','cdecl','stdcall','fastcall']),
 ('FFI',['unsafe']),('extern',['extern']),('内联汇编',['asm']),('系统调用',['syscall']),('架构',['arch']),('静态库',['archive']),
 ('运算符重载',['overload']),('索引运算符',['index']),('解引用重载',['overload_deref']),('调用运算符',['overload_call']),
 ('转换运算符',['overload_conv']),('复合赋值',['pluseq','compound']),('比较运算符',['overload_cmp']),('范围表达式',['dotdot']),
 ('切片运算符',['sliceop']),('具名参数',['namedarg','named_arg']),('默认参数',['defaultarg','default_arg']),('解构赋值',['destructure_assign']),
 ('空合并',['nullcoal','null_coal']),('可选链',['optchain','opt_chain']),('字符串',['string']),('UTF-8',['utf8']),('动态数组',['vec']),
 ('哈希表',['hashmap']),('切片类型',['slice']),('迭代器',['iter']),('字面量',['literal']),('格式化',['fmt','format']),
 ('字符串构建器',['strbuf','builder']),
 ('作用域',['scope']),('常量系统',['const']),('名称空间',['namespace']),('内联',['inline']),('属性',['attribute']),
 ('变参',['varargs','va']),('尾逗号',['trailing']),('可见性',['visibility']),('重导出',['reexport']),('多文件',['multifile']),
 ('条件编译',['ifdef','cond']),('文档注释',['doc']),('调试信息',['dwarf','debug']),('构建配置',['config','build','define']),
 ('宽度',['width']),('通配符',['wildcard','wild','通配']),('多返回值',['multiret','multi_ret']),
 ('编译期函数求值',['comptime','ctfe']),('字面量',['rawstr','interp','多行','插值','literal']),('可见性',['visibility','export','公开','私有']),
 ('链接模型',['link','linkar']),('胖指针',['fatptr']),('条件编译',['ifdef','cond']),('repr',['repr','packed','align']),
]
# D4 狗粮 主源实现词表（精确词表 · 逐项核对）：
#   为下列 168 个非定案机制补充“主源实现词” —— 每个词均取自该机制的
#   机制表描述 / 锚语法 / 主源实现标识，且经复算在 qcc_zh.jy 剥注释/字符串后的
#   code_text 中真实出现（出现次数与上下文见 _evidence/*/kw_map_evidence.tsv）；
#   不使用通用停用词、不在注释/字符串中塞词、不为凑 W3 加 #N 交叉引用。
#   这些词只作为该机制的精确语义关键词，参与机制↔锚映射与 D4 狗粮计数。
# D4 主源实现标识符（DOG_KW，只用于 W4 狗粮计数，不进入 D3 锚关键词匹配）：
#   每项列出该机制在编译器仓主源实现中真实出现的代码标识符（函数/变量/表/枚举值），
#   由状态机 strip 剥离注释与字符串/字符字面量后，在 qcc_zh.jy + qcc_rt.c + jyld.c 的
#   代码区逐词校验出现次数 > 0（缺失即 census 报错，杜绝字符串/注释关键词凑数）。
#   逐词文件/行号/上下文证据见 _evidence/<轮次>/kw_map_evidence.tsv。
DOG_KW = {
    1: ['移态', '移标'],
    2: ['共享借'],
    3: ['独占借'],
    4: ['存期标'],
    5: ['默认移动开', '移动转'],
    6: ['__qcc_rc_release'],
    7: ['共享原子', '克隆原子'],
    8: ['析构函'],
    9: ['类型表Copy'],
    10: ['借用表'],
    11: ['借返数'],
    12: ['__qcc_cell_get'],
    13: ['移动合'],
    14: ['类型含析构字段深', '析构在栈', '合成发射'],
    15: ['析构含值'],
    16: ['类型表Copy', '复制查'],
    17: ['移标', '域六'],
    18: ['借传位'],
    19: ['借写位'],
    20: ['槽忘'],
    22: ['指针字段标'],
    23: ['守卫析构呼'],
    24: ['移标发送'],
    25: ['槽弃'],
    26: ['末用'],
    27: ['存期表'],
    28: ['活过'],
    29: ['活过'],
    31: ['借传加'],
    32: ['闭包捕获表'],
    33: ['串弊'],
    34: ['串弊', '禁切片从'],
    35: ['存期名'],
    36: ['存期数'],
    37: ['活过', '存期表'],
    38: ['借返加'],
    39: ['借写加'],
    41: ['协程出参校'],
    42: ['全局通道名'],
    43: ['原子宽'],
    44: ['发原子码'],
    45: ['线程目标名'],
    46: ['async_register'],
    47: ['邮箱名'],
    48: ['async_step'],
    49: ['发屏障'],
    50: ['__qcc_cv_signal'],
    51: ['__qcc_rwlock_rd'],
    52: ['段降', '帧午'],
    53: ['结构化线程'],
    55: ['mtx_lock'],
    56: ['__qcc_sem_wait'],
    57: ['锁句序', '锁变有'],
    58: ['__qcc_barrier_wait'],
    59: ['__qcc_futex_wait'],
    60: ['__qcc_tp_submit'],
    61: ['__qcc_ws_submit_child'],
    62: ['__qcc_ws_children_join'],
    63: ['向量加'],
    64: ['__coro_main_fiber'],
    65: ['async_pump'],
    66: ['timer_delay'],
    67: ['__qcc_sc_cancelled'],
    68: ['造背压送块'],
    69: ['发源A', '发源B'],
    70: ['新失'],
    71: ['malloc'],
    72: ['错联字段源'],
    73: ['掩确定假'],
    74: ['序平'],
    75: ['可空槽表'],
    76: ['常量表达式求值'],
    77: ['溢出检查档'],
    78: ['未初始化移除'],
    79: ['free'],
    80: ['达集', '限止表'],
    81: ['段分', '中柒'],
    82: ['错误位', '错联标'],
    83: ['记错构'],
    84: ['err_chain'],
    85: ['间退一'],
    87: ['错待转'],
    88: ['abort'],
    89: ['净戌一'],
    90: ['缓属'],
    91: ['发布标'],
    92: ['浮折拒绝'],
    93: ['空指针检查档'],
    94: ['类型定型'],
    95: ['深伴', '深散'],
    96: ['单态名'],
    97: ['判别'],
    98: ['判绑变'],
    99: ['基础类型宽'],
    100: ['可空槽表'],
    101: ['后升', '串十', '虚成'],
    102: ['隔申', '反重'],
    103: ['约束'],
    104: ['别名表'],
    105: ['判荷项', '载荷构序'],
    106: ['递归环走', '待值型查'],
    107: ['cast32'],
    108: ['单态体'],
    109: ['线性表'],
    110: ['定长字符', '变量数组'],
    114: ['接口表'],
    115: ['父序'],
    116: ['函返接口'],
    117: ['任约束'],
    122: ['函返接口'],
    123: ['包细化检查'],
    126: ['父构序'],
    127: ['判型类'],
    132: ['判或数'],
    133: ['域退', '直肆'],
    134: ['判子绑名'],
    135: ['判绑名'],
    136: ['深弊'],
    138: ['池平'],
    140: ['解构型序'],
    141: ['前申'],
    142: ['通配已见', '绑进'],
    144: ['正戌', '值深'],
    145: ['臂绑号'],
    146: ['块延迟栈'],
    147: ['错待查'],
    149: ['__gen_init'],
    150: ['守卫条件析构'],
    151: ['顺利', '符一'],
    152: ['当前函数尾调'],
    153: ['择绑号R'],
    154: ['__qcc_sc_cancelled'],
    155: ['当进', '深值', '直平'],
    156: ['标签循环试深'],
    157: ['让名', '让块'],
    158: ['变量建块', '含通道新建'],
    159: ['错待消'],
    160: ['__qcc_exc_depth'],
    162: ['旁丁'],
    163: ['块延迟栈'],
    164: ['标签析构层', '断析构层'],
    165: ['迭代标识vv'],
    166: ['号排'],
    167: ['隔升'],
    168: ['查卫生'],
    169: ['约束'],
    170: ['常量表达式求值'],
    171: ['中属'],
    172: ['顺得', '副酉一'],
    173: ['注解项值表'],
    174: ['毛重'],
    175: ['变参名'],
    176: ['常量表达式求值64'],
    178: ['函数宏表'],
    179: ['替序'],
    181: ['卫生识别'],
    182: ['宏展开标'],
    183: ['导入归一'],
    184: ['定元甲', '定型序戊'],
    185: ['常阵查', '常阵名', '常阵值', '常阵长', '常阵数'],
    186: ['哈希值'],
    187: ['编函名'],
    189: ['当降', '计卯'],
    190: ['前亥'],
    191: ['用户行'],
    192: ['__qcc_test_run_all', '__qcc_test_reg'],
    193: ['父构序'],
    194: ['找槽函数'],
    195: ['接口表'],
    196: ['间戌'],
    197: ['尾可见字段'],
    198: ['覆查'],
    199: ['抽象拒'],
    200: ['槽函'],
    203: ['扩展方法名'],
    204: ['重载名'],
    207: ['源九一', '栈六'],
    208: ['纯函数表'],
    209: ['不变序'],
    210: ['闭包呼构'],
    211: ['闭包捕获表'],
    212: ['部参序'],
    213: ['管道链'],
    214: ['内建参逗'],
    215: ['__qcc_lazy_get'],
    216: ['查效应'],
    218: ['错待加'],
    219: ['数据流写拦'],
    220: ['数据流扫'],
    221: ['缓亥', '探R610'],
    222: ['函首参'],
    223: ['__arena_create'],
    224: ['匿栈计'],
    225: ['__qcc_pool_register'],
    226: ['判对齐'],
    227: ['__qcc_leak_report'],
    228: ['空指针查标'],
    229: ['__cow_create'],
    230: ['__qcc_map_create'],
    231: ['打包前缀B'],
    232: ['字段重排档'],
    233: ['字段位宽'],
    234: ['联合字段'],
    235: ['隔汇'],
    236: ['视图基节'],
    237: ['片序', '片P', '片N'],
    238: ['字段尺寸直'],
    239: ['对齐数'],
    240: ['SYSV形整'],
    241: ['链接模式'],
    242: ['外部符号查'],
    243: ['函数私有标', '函数私有除'],
    244: ['外函声'],
    246: ['load_library'],
    248: ['导出名'],
    249: ['不安全名'],
    250: ['带初定义'],
    251: ['甲言汇编形'],
    252: ['布_开', '布_读文'],
    253: ['缓三一'],
    254: ['parse_archive'],
    255: ['重载校验'],
    256: ['重载表'],
    257: ['重载校验', '重载表'],
    258: ['重载表', '重载校验'],
    259: ['重载校验', '重载表'],
    260: ['重载表', '重载校验'],
    261: ['重载校验', '重载表'],
    263: ['间壹一', '满柒二'],
    264: ['命名实参M'],
    265: ['解构型序'],
    266: ['首伍一'],
    267: ['__qcc_nstr_len'],
    268: ['初又', '半乙'],
    269: ['原长八'],
    270: ['__qcc_vec_push'],
    271: ['__qcc_ht_new'],
    272: ['视图低节', '视图高节'],
    273: ['迭代名vv'],
    274: ['池劣'],
    275: ['播P'],
    276: ['__qcc_str_build'],
    277: ['块深'],
    278: ['剩集', '外联'],
    279: ['名称空间块'],
    280: ['内联体收'],
    281: ['注解项值表'],
    282: ['__qcc_va_start'],
    283: ['许逗号'],
    284: ['尾可见字段'],
    285: ['重已登'],
    286: ['导入归一'],
    287: ['条件编译数'],
    288: ['末丙一'],
    289: ['调试生成'],
    290: ['__coro_stack_size'],
    291: ['命宏加'],
}

STOP = set('完整 系统 机制 支持 检查 控制 语义 类型 函数 表达式 运算符 模式 处理 管理 标记 模型 协议 特性 能力 规则 默认 可选 静态 动态 内部 外部 简单 详细 统一 通用 高级 低级 增强 深化 体系 流程 工具 方法 标准 规范 接口 实现 结构 数据 语言 程序 操作 行为 访问 输入 输出 转换 计算 求值 执行 编译 运行 定义 声明 使用 引用 绑定 约束 错误 异常 值 化 的 与 和 及 或 为 在 到 从 中 内 外 上 下 前 后 时 级 型 器 式 性 数 组 表 指 针 字 符串 内存 对象 变量 常量 参数 返回 细化 方案 设计 表达 运算 语句 子句 不是 通道 循环 标签 字段 闭包 捕获 泛型 继承'.split())
BLOCK_ASCII = set('''error errors default value values file files line lines index key data state scope order block field fields array arrays string strings float double struct union object objects result option source test tests check debug print write read size count list map set get put cast case break continue return while for loop match pattern module macro inline const static local global memory buffer pointer alloc free load store call args flags mode level depth width align padding layout repr mask shift overflow panic abort await async thread timer cancel send recv try catch throw finally guard label goto yield lazy pipe vector simd item items name names user users func function method methods class classes property props event events signal signals task tasks pool stack heap dest src dst len cap hash range step iter tuple dict val vals num nums tmp temp old new first last left right top bottom begin end start stop reset clear open close flush seed path dir root base off offset packing packed sizeof main'''.split())

def parse_manual():
    lines = io.open(MANUAL, encoding='utf-8', errors='ignore').read().splitlines()
    i0 = next(i for i,l in enumerate(lines) if '## 二、逐项明细' in l)
    i1 = next((i for i,l in enumerate(lines) if i > i0 and l.startswith('## ')), len(lines))
    mechs = {}; fam = 0
    for l in lines[i0:i1]:
        m = re.match(r'^###\s*族\s*(\d+)', l.strip())
        if m: fam = int(m.group(1)); continue
        if not l.strip().startswith('|'): continue
        cols = [c.strip() for c in l.strip().strip('|').split('|')]
        if not cols or not re.match(r'^#?\d+$', cols[0]): continue
        n = int(cols[0])
        if not (1 <= n <= 291): continue
        # status: explicit emoji in row (line may have shifted extra columns in legacy rows)
        st = 'NO' if '❌' in l else ('SHALLOW' if '🔴' in l else 'OK')
        name = cols[1] if len(cols) > 1 else ''
        mechs[n] = {'num': n, 'fam': fam, 'name': name, 'st': st, 'ding': ('定案' in l), 'line': l}
    return mechs

def extract_keywords(mechs):
    KW = {}
    for n, m in mechs.items():
        ks = []
        name = m['name']
        # English tokens in name (including parentheses)
        for mt in re.finditer(r'[A-Za-z_][A-Za-z0-9_+#.-]{1,}', name):
            x = mt.group(0).strip('.-')
            if len(x) >= 2 and x.lower() not in ('the','of','and','or','to','in','with','for','is','on','as','by','an','a','vs'):
                if x not in ks: ks.append(x)
        # Chinese segments (strip parentheticals)
        base = re.sub(r'（[^）]*）|\([^)]*\)', ' ', name)
        for part in re.split(r'[/、,，|\s]+', re.sub(r'[★☆*]', '', base)):
            part = part.strip()
            if 2 <= len(part) <= 24 and part not in STOP and not any(c in part for c in '，。、；：（）()「」【】|'):
                if part not in ks: ks.append(part)
        # curated aliases only by name match
        for cn, alis in SYN:
            if cn in name:
                for a in alis:
                    if a not in ks: ks.append(a)
        # (removed: manual description backticks are prose/syntax fragments, not per-mechanism keywords — 2026-12-19 深度口径去污染)
        for mt in re.finditer(r'FREEZE_NEVER_MATCH`([^`]{2,24})`', m['line']):
            t = mt.group(1).strip()
            if (2 <= len(t) <= 24 and t not in STOP and ' ' not in t and ';' not in t and '(' not in t
                    and not re.search(r'[\\/]', t) and not re.match(r'^L\d+', t)):
                if t not in ks: ks.append(t)
        if n == 220:
            # 精确口径 (#220 声明式数据流/依赖图): 去掉 泛用 dataflow/ssa/数据流 —— 它们 是
            # #219 单赋值约束 与 #220 共享前缀, 会把 dataflow219* 锚 错配进 #220 (实测 8 条)。
            ks = [k for k in ks if k not in ('dataflow', 'ssa', '数据流')]
            for ex in ('声明式', '依赖图', 'declarative', 'dataflow220'):
                if ex not in ks:
                    ks.append(ex)
        KW[n] = ks
    return KW

def comment_text(body):
    parts = re.findall(r'/\*[\s\S]*?\*/|//[^\n]*', body)
    txt = '\n'.join(p for p in parts if '@EXPECTED' not in p)
    return re.sub(r'\s+', ' ', txt)

def _strip_code_state_machine(src):
    """状态机剥离 C/甲言 注释与字符串/字符字面量（正确跳过转义，保留换行以便行号对齐）。"""
    out = []
    i = 0
    n = len(src)
    while i < n:
        c = src[i]
        if c == '/' and i + 1 < n and src[i + 1] == '*':
            i += 2
            while i + 1 < n and not (src[i] == '*' and src[i + 1] == '/'):
                if src[i] == '\n':
                    out.append('\n')
                i += 1
            i += 2
            continue
        if c == '/' and i + 1 < n and src[i + 1] == '/':
            while i < n and src[i] != '\n':
                i += 1
            continue
        if c == '"':
            i += 1
            while i < n:
                if src[i] == '\\' and i + 1 < n:
                    i += 2
                    continue
                if src[i] == '"':
                    i += 1
                    break
                if src[i] == '\n':
                    break
                i += 1
            out.append(' ')
            continue
        if c == "'":
            i += 1
            while i < n:
                if src[i] == '\\' and i + 1 < n:
                    i += 2
                    continue
                if src[i] == "'":
                    i += 1
                    break
                if src[i] == '\n':
                    break
                i += 1
            out.append(' ')
            continue
        out.append(c)
        i += 1
    return ''.join(out)

def code_text(src=None):
    # 默认拼合编译器仓三份主源实现；传 src 时仅剥离该文本（兼容旧调用）
    if src is not None:
        return _strip_code_state_machine(src)
    parts = []
    for p in SRCS:
        if os.path.exists(p):
            parts.append(_strip_code_state_machine(io.open(p, encoding='utf-8', errors='ignore').read()))
    return '\n'.join(parts)

_IDCH = 'A-Za-z0-9_\\u4e00-\\u9fff'
def dog_token_count(tok, code):
    if not tok:
        return 0
    pat = r'(?<![' + _IDCH + r'])' + re.escape(tok) + r'(?![' + _IDCH + r'])'
    return len(re.findall(pat, code))

def is_ascii(t):
    return bool(re.fullmatch(r'[A-Za-z0-9_+#.-]+', t))

def match_token(t, fname, fname_low, comment):
    if is_ascii(t):
        t2 = t.lower()
        alts = {t2, t2.replace('-', '_'), t2.replace('_', '-')}
        for a in alts:
            if re.search(r'(?<![a-z])' + re.escape(a) + r'(?![a-z])', fname_low):
                return True
        if len(t) >= 5 and t2 not in BLOCK_ASCII:
            for a in alts:
                if re.search(r'(?<![A-Za-z0-9_])' + re.escape(a) + r'(?![A-Za-z0-9_])', comment, re.I):
                    return True
        return False
    return (t in fname) or (t in comment)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default=os.path.join(ROOT, 'scripts', '_mech_depth_matrix.tsv'))
    ap.add_argument('--map-out', default=None)
    ap.add_argument('--write-keywords', default=None)
    a = ap.parse_args()
    mechs = parse_manual()
    KW = extract_keywords(mechs)
    files = sorted(f for f in os.listdir(ANCDIR) if f.startswith('feat') and f.endswith('.c'))
    bodies = {f: io.open(os.path.join(ANCDIR, f), encoding='utf-8', errors='ignore').read() for f in files}
    comments = {f: comment_text(b) for f, b in bodies.items()}
    fn_low = {f: f.lower() for f in files}
    kinds = {}
    for f, b in bodies.items():
        # 负锚 还包括 运行时陷阱锚: @EXPECTED exit:nonzero / exit:<非零> / 文件名 _trap / compile_fail
        neg_runtime = re.search(r'@EXPECTED\s+exit:(?:nonzero|[1-9]\d*)', b) or '_trap' in f
        kinds[f] = ('neg' if (re.search(r'@EXPECTED\s+err:', b) or '_neg' in f or neg_runtime)
                    else ('pos' if (re.search(r'@EXPECTED\s+out:', b) or '_ok' in f or 'compile_fail' in b) else 'other'))
    # explicit #N mechanism refs
    ref = collections.defaultdict(set)
    for f, b in bodies.items():
        for m in re.finditer(r'(?:#|＃)\s*(\d{1,3})\b', b):
            n = int(m.group(1))
            if n in mechs: ref[n].add(f)
    # token index
    tok_hits = {}
    all_tokens = sorted(set(t for v in KW.values() for t in v))
    for t in all_tokens:
        hit = set()
        for f in files:
            if match_token(t, f, fn_low[f], comments[f]):
                hit.add(f)
        tok_hits[t] = hit
    code = code_text()
    missing_dog = [(n, t) for n in sorted(DOG_KW) for t in DOG_KW[n] if dog_token_count(t, code) == 0]
    if missing_dog:
        print('ERROR DOG_KW tokens absent in stripped main source:', missing_dog)
        return 2
    # DOG_KW 相关性绑定校验: 每个 (机制, 词) 必须在 scripts/_dog_relevance.tsv 登记
    # 精确 file:line，且该行剥离注释/字符串后确实包含该词（防通用词/错位词伪狗粮）。
    rel_path = os.path.join(ANCDIR, '_dog_relevance.tsv')
    if not os.path.exists(rel_path):
        print('ERROR missing DOG relevance file:', rel_path)
        return 3
    rel = {}
    for ln in io.open(rel_path, encoding='utf-8').read().splitlines()[1:]:
        if not ln.strip(): continue
        c = ln.split('\t')
        if len(c) < 5: continue
        rel[(int(c[0]), c[2])] = (c[3], int(c[4]))
    want = {(n, t) for n in DOG_KW for t in DOG_KW[n]}
    if set(rel) != want:
        extra = sorted(set(rel) - want)[:8]; absent = sorted(want - set(rel))[:8]
        print('ERROR DOG relevance set mismatch extra=%s absent=%s' % (extra, absent))
        return 3
    scache = {}
    for (n, tok), (f, lno) in sorted(rel.items()):
        if f not in scache:
            scache[f] = _strip_code_state_machine(io.open(os.path.join(ROOT, f), encoding='utf-8', errors='ignore').read()).splitlines()
        lines = scache[f]
        if lno < 1 or lno > len(lines) or dog_token_count(tok, lines[lno - 1]) == 0:
            print('ERROR DOG relevance mismatch #%d %s not on %s:%d' % (n, tok, f, lno))
            return 3
    rows = []; map_rows = []; matched_anchors = set()
    for n in sorted(mechs):
        m = mechs[n]
        aset = set(ref.get(n, set()))
        reasons = {f: '#N' for f in aset}
        for t in KW[n]:
            for f in tok_hits.get(t, ()):
                if f not in aset:
                    aset.add(f); reasons[f] = t
        pos = sum(1 for f in aset if kinds[f] == 'pos')
        neg = sum(1 for f in aset if kinds[f] == 'neg')
        oth = len(aset) - pos - neg
        # W4 主源狗粮 = 仅 DOG_KW 人工核定的实现标识符命中（剥注释/字符串后）；
        # 名称派生关键词 KW 只用于 D3 锚匹配，不计入 W4（防通用词/注释词伪狗粮）
        dog = 0
        for t in DOG_KW.get(n, ()):
            dog += dog_token_count(t, code)
        w1 = 1 if (m['st'] == 'OK' and not m['ding']) else 0
        w2 = 1 if (pos > 0 and neg > 0) else 0
        w3 = 1 if len(aset) >= 40 else 0
        w4 = 1 if dog > 0 else 0
        tier = 'S0' if (w1 and w2 and w3 and w4) else ('S1' if (w2 and w4) else ('S2' if w2 else ('S3' if len(aset) > 0 else 'S4')))
        rows.append('\t'.join(map(str, [n, m['fam'], m['name'], m['st'], int(m['ding']), pos, neg, oth, len(aset), dog, w1, w2, w3, w4, tier, ','.join(sorted(aset)), ','.join(KW[n])])))
        if a.map_out:
            for f in sorted(aset):
                map_rows.append('%s\t%d\t%s → #%d %s' % (f, n, reasons[f], n, m['name']))
                matched_anchors.add(f)
    hdr = 'num\tfam\tname\tstatus\tdingan\tpos\tneg\tother\ttotal\tdogfood\tW1\tW2\tW3\tW4\ttier\tanchors\tkeywords'
    io.open(a.out, 'w', encoding='utf-8', newline='\n').write(hdr + '\n' + '\n'.join(rows) + '\n')
    if a.map_out:
        for f in files:
            if f.startswith('feat_zh_') and f not in matched_anchors:
                map_rows.append('%s\t-\t未匹配到 291 机制关键词（保留锚登记）' % f)
        io.open(a.map_out, 'w', encoding='utf-8', newline='\n').write('# generated by scripts/mech_depth_census.py (keywords + #N refs, with reason)\nanchor\tmech_num\treason\n' + '\n'.join(map_rows) + '\n')
    if a.write_keywords:
        io.open(a.write_keywords, 'w', encoding='utf-8', newline='\n').write('num\tname\tkeywords\n' + '\n'.join('%d\t%s\t%s' % (n, mechs[n]['name'], ','.join(KW[n])) for n in sorted(mechs)) + '\n')
    cnt = collections.Counter(r.split('\t')[14] for r in rows)
    print('mechanisms=%d tiers=%s' % (len(rows), dict(sorted(cnt.items()))))
    print('D1_impl=%d D2_bilateral=%d D3_ge40=%d D4_dogfood=%d zero_anchor=%d dingan=%d' % (
        sum(1 for r in rows if r.split('\t')[10] == '1'),
        sum(1 for r in rows if r.split('\t')[11] == '1'),
        sum(1 for r in rows if r.split('\t')[12] == '1'),
        sum(1 for r in rows if r.split('\t')[13] == '1'),
        sum(1 for r in rows if int(r.split('\t')[8]) == 0),
        sum(1 for r in rows if r.split('\t')[4] == '1')))
    print('written', a.out)
    return 0

if __name__ == '__main__':
    sys.exit(main())
