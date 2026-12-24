# -*- coding: utf-8 -*-
"""gen_entry —— 生成《甲言全地图 · 入口》（可复算）。

为什么用 Python 而非 PowerShell（atlas 其余生成器是 ps1）:
  大哥 2026-09-19 记录的三个 PS 5.1 坑（BOM 剥落→GBK 乱码 · 变量名大小写不敏感 · 引号不配对）
  都会表现为「看着正常却跑不动」。入口文档是**最常被读**的文件，故用 Python 保稳。

输出: C:\\Users\\Administrator\\Desktop\\grok-build\\_ATLAS_ENTRY.md
用法: python gen_entry.py
"""
import io, json, os, re, subprocess, sys, time as _time

REP = r'C:\Users\Administrator\Desktop\qiyuan-jiayan'
GB = r'C:\Users\Administrator\Desktop\grok-build'
OUT = os.path.join(GB, '_ATLAS_ENTRY.md')
ATLAS = os.path.join(REP, 'memory', 'atlas')

def read(p, enc='utf-8-sig', err='replace'):
    try:
        return io.open(p, encoding=enc, errors=err).read()
    except Exception:
        return ''

def sh(*args, cwd=None):
    try:
        r = subprocess.run(list(args), capture_output=True, encoding='utf-8', errors='replace',
                           timeout=60, cwd=cwd)
        return (r.stdout or '').strip()
    except Exception:
        return ''

# ---- T0-4 (2026-10-10) staleness 校验：生成物 mtime 落后于所在仓 HEAD 提交时间 ⟹ 告警 ----
#   由来（`_LONG_MARCH_V2` 批次0 T0-4）：`_LONG_MARCH_V2` §一·4 「同步滞后」有实锤 ——
#   生成物落后于源码/提交，入口读到的数字就与实况脱钩，且**看不出来**（表是快照）。
#   本模式**不生成**，只检查；落后 ⟹ 打印清单 + exit 1（供 CI/开工脚本调用）。
if '--check-stale' in sys.argv:
    def _head_ct(repo):
        t = sh('git', '-C', repo, 'log', '-1', '--format=%ct')
        try:
            return int(t)
        except Exception:
            return 0
    _tg = [
        (os.path.join(GB, '_ATLAS_ENTRY.md'), GB, 'gen_entry.py'),
        (os.path.join(GB, '_缺口任务台账.md'), GB, 'build_gap_ledger.py'),
        (os.path.join(GB, '_特性深度逐项清单.md'), GB, 'gen_depth_items.py'),
        # ⚠️ 不含 gate_baselines.json —— 该文件是**幂等设计**（内容未变则沿用原 time）
        #    ⟹ 它永远 '落后'，拿 mtime 比 HEAD 是**假告警**（本工具首跑即踩到，2026-10-10）。
    ]
    _stale = []
    for _f, _repo, _gen in _tg:
        if not os.path.exists(_f):
            _stale.append((_f, '**文件不存在**', _gen))
            continue
        _ht = _head_ct(_repo)
        _mt = int(os.path.getmtime(_f))
        if _ht and _mt < _ht:
            _stale.append((_f, '生成物 %s < HEAD %s（落后 %d 秒）'
                           % (_time.strftime('%Y-%m-%d %H:%M:%S', _time.localtime(_mt)),
                              _time.strftime('%Y-%m-%d %H:%M:%S', _time.localtime(_ht)),
                              _ht - _mt), _gen))
    if _stale:
        print('[STALE] 有 %d 个生成物落后于 HEAD —— 重跑对应生成器：' % len(_stale))
        for _f, _why, _gen in _stale:
            print('  - %s\n      %s\n      ⟹ 重跑 %s' % (_f, _why, _gen))
        sys.exit(1)
    print('[STALE] OK：%d 个生成物均不落后于各仓 HEAD。' % len(_tg))
    sys.exit(0)

# ---- 1. 不动点 与 站史 ----
bz = read(os.path.join(REP, 'scripts', 'build_zh.ps1'))
m = re.search(r"^\$expected\s*=\s*'([0-9A-Fa-f]{8})'", bz, re.M)
fp = m.group(1).upper() if m else '?'
hist = re.findall(r"^\$expected_旧\d*\s*=\s*'([0-9A-Fa-f]{8})'", bz, re.M)
n_station_vars = len(hist) + (1 if m else 0)

# ---- 2. HEAD ----
head_rep = sh('git', 'log', '-1', '--format=%h', cwd=REP) or '?'
head_gb = sh('git', 'log', '-1', '--format=%h', cwd=GB) or '?'
# 编译器**代码提交**（qcc_zh.jy 的最后一次提交）—— 测试资产/文档提交会推高 HEAD，
# 但收口闸的 compiler_head 口径是代码提交；入口必须同时给出两者，否则闸判 STALE。
head_code = sh('git', 'log', '-1', '--format=%h', '--', 'srclib_jiayan/qcc_zh.jy', cwd=REP) or '?'

# ---- 3. zh-feat 锚数 (import run_tests_zh 取 CORE_FEAT 真长度; 正则会被注释噪声干扰) ----
anchors = 0
try:
    import importlib.util as _ilu
    _p = os.path.join(REP, 'scripts', 'run_tests_zh.py')
    _spec = _ilu.spec_from_file_location('_rtz', _p)
    _m = _ilu.module_from_spec(_spec)
    _spec.loader.exec_module(_m)
    anchors = len(_m.CORE_FEAT)
except Exception as _e:
    anchors = -1

# ---- 3b. 净缺口 (读 grok-build/_缺口任务台账.md §三 逐项行数; R614 加, 供 criterion 4 三处比对) ----
gapn = -1
_m2 = re.search(r'## 三、逐项台账（(\d+) 项）', read(os.path.join(GB, '_缺口任务台账.md')))
if _m2:
    gapn = int(_m2.group(1))

# ---- 3c. 深度三段 (读 grok-build/_特性深度逐项清单.md; R615 加 — 大哥 2026-09-19「关键在中间那一段」) ----
t3 = (-1, -1, -1)
_g = read(os.path.join(GB, '_特性深度逐项清单.md'))
if _g:
    _a = re.search(r'\*\*① 未接入\*\* \| \*\*(\d+)\*\*', _g)
    _b = re.search(r'\*\*② 接入了、但未到深度\*\* \| \*\*(\d+)\*\*', _g)
    _c = re.search(r'\*\*③ 已到深度\*\* \| \*\*(\d+)\*\*', _g)
    if _a and _b and _c:
        t3 = (int(_a.group(1)), int(_b.group(1)), int(_c.group(1)))

# ---- 4. 语料闸基线 ----
cb_path = os.path.join(REP, 'scripts', 'corpus_baseline.json')
cb_fp = '未落盘'
if os.path.exists(cb_path):
    try:
        cb = json.loads(read(cb_path))
        cb_fp = str(cb.get('fixed', '?')).upper()[:8]
        cb_t = str(cb.get('time', ''))[:16]
        cb_fp = '%s @ %s' % (cb_fp, cb_t)
    except Exception:
        cb_fp = '读取失败'

TABLES = [
    ('①', '补丁表', '打了多少补丁？多少是临时性？', 'gen_patch_truth'),
    ('②', '真系统表', '甲言**本该长成什么样**？', 'gen_patch_truth'),
    ('③', '缺陷表', '现在有哪些**病**？（索引页）', 'gen_ledgers'),
    ('④', '根因修复表', '**为什么**会错（不是改了什么）', 'gen_rootcause'),
    ('⑤', '路线表', '现在打哪几条**战线**？（索引页）', 'gen_ledgers'),
    ('⑥', '语法表', '语法骨架长什么样？（索引页）', 'gen_syntax'),
    ('⑦', '特性表', '291 个机制性特性都是什么？', 'gen_features'),
    ('⑧', '踩坑表', '干活的**工艺**踩过哪些坑？', 'gen_ledgers'),
    ('⑨', '工具表', '手上有哪些工具？哪个是主工具？', 'gen_tools'),
    ('⑩', '溯源表', '拿到一个**编号**，全部痕迹在哪？', 'gen_trace'),
    ('⑪', '站史表', '走过哪些**不动点**？当前是哪个？', 'gen_stations'),
    ('⑫', '判据表', '全项目的**判据**有哪些？', 'gen_criteria'),
    ('⑬', '闸门表', '有几道闸？基线过期没？', 'gen_gates'),
    ('⑭', '中文字符表', '源码里的中文**分几层**？', 'gen_chinese'),
]

LOOKUP = [
    ('知道现在有哪些**病**', '③ 缺陷表', '`qiyuan-jiayan\\memory\\construction\\甲言挂账总清单_20260917.md`'),
    ('知道**为什么**会错', '④ 根因修复表', '`memory\\atlas\\04_根因修复表.md`'),
    ('知道某编号的**全部痕迹**', '⑩ 溯源表', '`memory\\atlas\\10_溯源表.md`'),
    ('知道甲言**该长成什么样**', '② 真系统表', '`memory\\atlas\\02_真系统表.md`'),
    ('知道打了多少**补丁**', '① 补丁表', '`memory\\atlas\\01_补丁表.md`'),
    ('知道当前**战线**', '⑤ 路线表', '`memory\\atlas\\05_路线表.md`'),
    ('知道**判据**有哪些', '⑫ 判据表', '`memory\\atlas\\12_判据表.md`'),
    ('知道不动点的**时间线**', '⑪ 站史表', '`memory\\atlas\\11_站史表.md`'),
    ('知道**闸**的基线', '⑬ 闸门表', '`memory\\atlas\\13_闸门表.md`'),
    ('知道源码**中文分层**', '⑭ 中文字符表', '`memory\\atlas\\14_中文字符表.md`'),
]

lines = []
lines.append('# 🗺 甲言全地图 · 入口')
lines.append('')
lines.append('> 启元建 · 由 `scripts/gen_entry.py` **自动生成**（勿手改）。')
# 2026-10-27（R890）：**不写生成时刻**。原先这里写 `生成于 %H:%M`，于是每次收口
# `closeout.py` 调本生成器都会把本文件打脏 —— 收口 PASS 却永远留下未提交改动，
# 「工作区干净」这条断言就没法复算。时刻改由本轮证据日志承载（它本来就每轮不同）。
lines.append('> 生成时刻不入文件（否则每次收口必脏）：见 `grok-build/_evidence/` 最新轮 `logs/ledger_gates.log`。')
lines.append('> **新会话读这一份就够**。详细 14 表在 `qiyuan-jiayan\\memory\\atlas\\`。')
lines.append('> 本文件的数字**全部可复算** —— 对不上就跑 §四 的命令。')
lines.append('')

# ---- 现役终态账（2026-10-27 新增）----
# 由来：`Agents.md` 写「现役数字以 `_ATLAS_ENTRY.md` 为准」，可本入口一直没有**台账终态账**，
# 于是每次汇报的顶部表只能手抄（抄过 9/16、120/39 等多版）⟹ 同一问题被 skeptic 打回六轮。
# 现在直接把 `grok-build/_GOAL_STATE.json`（唯一机器源）渲染进**入口顶部**，与 `closeout.py --header` 同值。
_gs = os.path.join(GB, '_GOAL_STATE.json')
if os.path.exists(_gs):
    try:
        _d = json.loads(read(_gs))
        _c = _d['counts']
        lines.append('## ★ 现役终态账（生成 · 唯一机器源 = `grok-build/_GOAL_STATE.json`）')
        lines.append('')
        lines.append('| 项 | 值 |')
        lines.append('|:--|:--|')
        lines.append('| 台账 | **%d = in_progress %d / open %d / blocked %d / fixed %d / settled %d** |'
                     % (_c['total'], _c['in_progress'], _c['open'], _c['blocked'],
                        _c['fixed'], _c['settled']))
        lines.append('| blocked | %s |' % ('、'.join('`%s`' % x for x in _d.get('blocked', [])) or '（无）'))
        lines.append('| pending_signoff | %s |'
                     % ('、'.join('`%s`' % x for x in _d.get('pending_signoff', [])) or '（无）'))
        lines.append('| 不动点 | **`%s`**（`v1 == v2`）|' % _d.get('fixed_point', '?'))
        lines.append('| 编译器仓 HEAD | `%s` |' % _d.get('compiler_head', '?'))
        lines.append('')
        lines.append('> 本表每次重生成；与 `closeout.py --plan <plan> --header` 的输出逐字同值。')
        lines.append('> 任何**别处**看到的 `fixed/settled` 数字，若与本表不同即为历史说法（见 '
                     '`grok-build/_evidence/20261027_orders_closeout/SUPERSEDED_CLAIMS.md`）。')
        lines.append('')
    except Exception:
        pass

lines.append('---')
lines.append('')
lines.append('## 〇、甲言是什么（先读这 15 行，再查表）')
lines.append('')
lines.append('**甲言** = 一个**中文关键字**的**自举编译器** —— 用中文写词法/语法/代码生成，直接产出 x86-64 PE。')
lines.append('')
lines.append('| 项 | 值 |')
lines.append('|:--|:--|')
lines.append('| **本体（单一权威源）** | `qiyuan-jiayan\\srclib_jiayan\\qcc_zh.jy`（约 **307 万字节 / 2.7 万行**，UTF-8 + CRLF）|')
lines.append('| **它编什么** | ① **C 兼容源码**（%d 行为锚 / Lua / zlib / git / srclib 语料）② **它自己**（自举）|' % anchors)
lines.append('| **编译链** | `seed.exe 编源码 → v1 → v2 → …` 直到 **vk == v(k+1)** = **不动点**（取 SHA256 前 8 位）|')
lines.append('')
lines.append('**什么叫通过**（七闸 + 锚三关）：')
lines.append('')
lines.append('| 闸 | 判据 |')
lines.append('|:--|:--|')
lines.append('| **自举** | 用不动点作种子再编一次，**原样复现**（一步收敛）|')
lines.append('| **zh-feat** | %d 个行为断言锚全绿 |' % anchors)
lines.append('| **净缺口** | **%d** | 数 `grok-build\\_缺口任务台账.md` §三 逐项行数（`build_gap_ledger.py` 现算）|' % gapn)
lines.append('| **深度三段 ①/②/③** | **%d / %d / %d** | `_特性深度逐项清单.md`（`gen_depth_items.py` 现算；**② = 档位✅但档案无逐条证据 = 「打磨一致深」的靶单**）|' % t3)
lines.append('| 各白名单编译基线（Lua / zlib / git quick / srclib）| 以 `qiyuan-jiayan\\scripts\\gate_baselines.json` 为准（本生成器落盘；zlib = white_list 12 + known_fail 3）|')
lines.append('| **锚三关** | ① gcc 逐值 ② 新编译器 PASS ③ **旧编译器必红**（证明这一刀真改了行为）|')
lines.append('')
lines.append('**怎么干活**（单站闭环）：**根因 → 修法 → 判据矩阵 → 七闸零回归 → 自举收敛 → 提交 → 更新本入口**。')
lines.append('铁律：**能根治绝不打补丁** · **哈希说了算** · **零回归高于单点修复** · **推理全程中文**。')
lines.append('')
lines.append('**三个最容易踩的坑**（血泪）：')
lines.append('① **对称错误** —— 读写走同一条错路径 ⟹ 地址自洽 ⟹ **看着通过**（第 118/124 站各踩一次）；')
lines.append('② **降级表示** —— GNU 语句表达式 `({…})` 在 AST 里**就是** `节点_二元(逗号)`，通用处理会踩到它；')
lines.append('③ **并发伪造崩溃** —— 闸与二分同时跑会报 `0xC0000005` **假回归**（本会话踩 4 次）。')
lines.append('')
lines.append('---')
lines.append('')
# ---- 已定案 · 勿重开（由 memory/atlas/_SETTLED.md 渲染）----
# 由来（2026-09-25 审计岗）：`裸 char 符号性` 被重开 2 次 —— 定案只躺在 _DEBT_INDEX.md 流水里，
# 入口读不到 ⟹ 下次开工必然重开。本节点保证「定案 = 入口可见」。
# ⚠ 入口减肥（2026-09-28 审计）：原实现把 `_SETTLED.md` **整份**塞进入口。
#   而该文件采用「只追加」纪律 ⟹ §9.0–§9.183 过程段累积 6000+ 行 ⟹ 入口涨到 **570 KB**
#   ⟹ 「新会话读这一份就够」彻底失效（头部自称 9 KB，实际差 43 倍）。
#   现改为：只渲染【结论层】（§一–§九 定案/假阳性/止损 + §十 当前挂账总表），
#   过程段折叠成一行指针 —— **全文仍在 `_SETTLED.md`，按需 `grep "§9\."` 取用**，零信息丢失。
def _conclusion_layer(text):
    """把 _SETTLED.md 切成「结论层」：跳过 `### §9.N` 过程段（含其 `#### ` 子节）。"""
    out, in_proc, marked, n_seg, n_skip = [], False, False, 0, 0
    for ln in text.split('\n'):
        if re.match(r'^#{3,4}\s*[§]?9\.\d+', ln):
            n_seg += 1
            if not marked:
                out.append('')
                out.append('> 📦 **§9.0–§9.183 过程段已在入口折叠**（逐轮攻坚记录）——'
                           '全文见 `qiyuan-jiayan\\memory\\atlas\\_SETTLED.md`，用 `grep "§9\\."` 取用。')
                out.append('> 入口只保留**结论层**：§一–§九（定案 / 假阳性 / 止损降级）+ **§十（当前挂账总表）**。')
                out.append('')
                marked = True
            in_proc = True
            continue
        if in_proc:
            if re.match(r'^##\s', ln):
                in_proc = False          # 更高级标题 ⟹ 过程段结束，该行保留
                out.append(ln)
            else:
                n_skip += 1
            continue
        out.append(ln)
    return '\n'.join(out), n_seg, n_skip

_settled_raw = read(os.path.join(ATLAS, '_SETTLED.md')).strip()
_settled, _n_seg, _n_skip = _conclusion_layer(_settled_raw) if _settled_raw else ('', 0, 0)
# ---- T0-1 (2026-10-10) 权威链一页纸：四本账从属 ----
lines.append('## 🔗 权威链（四本账从属 · **开工第二句**）')
lines.append('')
lines.append('> **本节由 `gen_entry.py` 渲染** —— 改账本从属关系请改生成器，**不要手改入口**。')
lines.append('')
lines.append('| 问题 | 写在哪（**唯一权威**） | 谁算/怎么查 |')
lines.append('|:--|:--|:--|')
lines.append('| **定案**（判为非缺陷 / 假阳性 / 止损降级） | `qiyuan-jiayan\\memory\\atlas\\_SETTLED.md`（§一–§九 **结论层**；§9.N 过程段全文仍在该文件） | 手工，**只追加** |')
lines.append('| **收口 / 缺陷流水**（R 系列，每项终态） | `grok-build\\_DEBT_INDEX.md` —— 真修复写 **锚名 + 提交号**；挂账写 **探针路径 + 下一刀 `文件:行号`** | 手工；`grep <项号> _DEBT_INDEX.md` 可查 |')
lines.append('| **净缺口 / 已闭环** | `grok-build\\_缺口任务台账.md`（§三 净缺口 · §四 已闭环） | `build_gap_ledger.py` **现算** |')
lines.append('| **深度 ①/②/③** | `qiyuan-jiayan\\memory\\atlas\\_深度晋升台账.md`（②→③ 的**唯一权威**） | `gen_depth_items.py` **现算** |')
lines.append('| **长线排期** | `grok-build\\_LONG_MARCH_V2_20261010.md`（旧 MASTER 冻结为**站志**） | 手工 |')
lines.append('| **不动点 / 锚数 / 语料基线** | `scripts\\build_zh.ps1` 的 `$expected` · `scripts\\run_tests_zh.py` 的 `CORE_FEAT`（**唯一源**） | 本入口报告的数字**全部由生成器现算** |')
lines.append('')
lines.append('> **铁律**：**表是快照、生成器是真理** —— 四处数字不一致时 **先查生成器，别改数据**。')
lines.append('> **定案 = 入口可见**：否则必被重开（`裸 char 符号性` 两次复发即因此）。')
lines.append('')
if _settled:
    lines.append('## ⛔ 已定案 · 勿重开（**开工先看这一节**）')
    lines.append('')
    lines.append('> 来源：`qiyuan-jiayan\\memory\\atlas\\_SETTLED.md`（本节点由 `gen_entry.py` 自动渲染，**不要手改入口**）。')
    lines.append('> **为什么要这一节**：`裸 char 符号性` 议题已被**重开 2 次**（C5 刀2 · 第 357 站 t2）——')
    lines.append('> 定案原本只躺在 `_DEBT_INDEX.md` 的流水段，**入口读不到 ⟹ 下次开工必然重开**。')
    lines.append('')
    lines.append(_settled)
    lines.append('')
    if _n_seg:
        lines.append('> 📦 **折叠统计**：过程段 **%d 段 / %d 行**已跳过 —— 完整原文在 `memory\\atlas\\_SETTLED.md`。'
                     % (_n_seg, _n_skip))
        lines.append('')
    lines.append('---')
    lines.append('')
lines.append('## 一、我现在在哪')
lines.append('')
lines.append('| 项 | 值 | 复算 |')
lines.append('|:--|:--|:--|')
lines.append('| **不动点** | **`%s`** | `Select-String "\\$expected = " qiyuan-jiayan\\scripts\\build_zh.ps1` |' % fp)
lines.append('| 甲言 HEAD（生成时） | `%s` | `git -C qiyuan-jiayan log --oneline -1` |' % head_rep)
lines.append('| **编译器代码提交**（qcc_zh.jy） | **`%s`** | `git -C qiyuan-jiayan log -1 --format=%%h -- srclib_jiayan/qcc_zh.jy` |' % head_code)
lines.append('| grok-build HEAD | 见 `_closure_manifest.json` 的 `ledger_head`（publish_closure.py 封板） | — |')
lines.append('| zh-feat 锚数 | **%d** | 数 `scripts/run_tests_zh.py` 的 CORE_FEAT 条目 |' % anchors)
# R440 (2026-10-02 虾米): 现役深度口径 **进入口** —— 治好「入口读不到 ⟹ 下次开工重开/漏读」的病
#   (同 _SETTLED 的设立缘由). 值由 gen_depth_tiers.ps1 读 `_深度晋升台账.md` 数据驱动算出并落快照,
#   本处只**读快照**(不重算、不硬编) ⟹ 保持「生成器是真理、表是快照」的单一权威链.
_snap = os.path.join(ATLAS, '18_深度口径快照.txt')
_depth = {}
try:
    with open(_snap, encoding='utf-8') as _f:
        for _ln in _f:
            if '=' in _ln:
                _k, _v = _ln.strip().split('=', 1)
                _depth[_k] = _v
except Exception:
    pass
if 'value' in _depth:
    lines.append('| **现役深度口径（⑱ 表）** | **%s / 291** | `powershell -File memory\\atlas\\tools\\gen_depth_tiers.ps1`'
                 '（= 基线 %s + 晋升 %s 行；明细见 ⑱ 表 / `_深度晋升台账.md`） |'
                 % (_depth['value'], _depth.get('baseline', '?'), _depth.get('promotions', '?')))
lines.append('| 站史变量条目 | %d | 见 ⑪ 站史表 |' % n_station_vars)
lines.append('| 语料闸基线 | `%s` | `qiyuan-jiayan\\scripts\\corpus_baseline.json` |' % cb_fp)
lines.append('')
lines.append('> ⚠ **闸的通过数（zh-feat / Lua / zlib / git / srclib）以最近一次运行日志为准**，')
lines.append('> 本文件只登记「锚数」与「基线指针」—— 因为**通过数必须实跑才知道**。')
lines.append('')
lines.append('---')
lines.append('')
lines.append('## 二、14 表导航（想知道什么，点哪张）')
lines.append('')
lines.append('| 表 | 回答什么问题 | 复算命令 |')
lines.append('|:--|:--|:--|')
for num, name, what, gen in TABLES:
    lines.append('| **%s %s** | %s | `powershell -File memory\\atlas\\tools\\%s.ps1` |' % (num, name, what, gen))
lines.append('')
lines.append('---')
lines.append('')
lines.append('## 三、速查')
lines.append('')
lines.append('| 我想… | 去哪 | 具体文件 |')
lines.append('|:--|:--|:--|')
for q, t, p in LOOKUP:
    lines.append('| %s | **%s** | %s |' % (q, t, p))
lines.append('')
lines.append('---')
lines.append('')
lines.append('## 四、复算一切（一条命令）')
lines.append('')
lines.append('```powershell')
lines.append('cd C:\\Users\\Administrator\\Desktop\\qiyuan-jiayan')
lines.append("foreach ($g in 'stations','gates','chinese','trace','criteria','features','ledgers','patch_truth','rootcause','tools','syntax','sources') {")
lines.append('    powershell -NoProfile -ExecutionPolicy Bypass -File "memory\\atlas\\tools\\gen_$g.ps1"')
lines.append('}')
lines.append('python scripts\\gen_entry.py   # 本文件自身')
lines.append('```')
lines.append('')
lines.append('跑完对照各表头部的「复算结果」段 —— **不一致即表已失真，以生成器为准**。')
lines.append('')
lines.append('---')
lines.append('')
lines.append('## 五、读法纪律（血泪）')
lines.append('')
lines.append('1. **不要通读 `_BOOT.md`（200KB+）** —— 读本文件 + 按 §三 点开对应表。')
lines.append('2. **数字对不上 ⟹ 表失真 ⟹ 跑生成器**（atlas 的设计：**表是快照、生成器是真理**）。')
lines.append('3. **跨表引用一律带描述** —— 同一编号在不同地方含义可能不同（例 `A2`）。')
lines.append('4. **单源统计 = 假全景** —— 施工日志有**两处**：')
lines.append('   `qiyuan-jiayan\\memory\\construction\\`（846 件）+ `grok-build\\memory\\construction\\`（298 件，虾米侧）。')
lines.append('5. **闸与二分不可并发** —— 并发会伪造 `0xC0000005` 假崩溃（本会话踩过 4 次）。')
lines.append('6. **复算前先校准量具（编码）** —— 凡**中文匹配**的脚本（① 补丁表按中文标题判救火型 / ⑫ 判据表按正则扫台账）')
lines.append('   必须先断言编码：PS 5.1 默认按 GBK 解 `git log` 的 UTF-8 中文输出 ⟹ 关键词**全部失效** ⟹ **量具假掉**。')
lines.append('   实测代价（2026-09-19）：救火数 **645 → 假跌 18**、判据数 **16 → 假涨 17**，两条假数都曾被我当成「表失真」写进审计报告。')
lines.append('   **量具坏了，审计产出的是「具体的假问题」，不是「没问题」** —— 还带数字，最有欺骗性。')
lines.append('7. **发现差异时，先改测量、后改数据** —— 直接改数据会把**本来正确**的历史记录改掉（同日教训：我改错了 `_README.md`）。')
lines.append('   ⟹ 铁律：**机器产出的数字压过人的直觉**；「16 条 vs A–Q 17 个字母」这类矛盾，先问「两边的数法差在哪」。')
lines.append('')
lines.append('---')
lines.append('')
lines.append('## 六、战略坐标')
lines.append('')
lines.append('- **S8 立项**（大哥 2026-09-19）：`节浮标[]` 一族平表旁路未进类型系统。')
lines.append('  **① 步《浮性规则清单》已交付**：打标点 **60 处 ÷ 本质规则 4 条**（细分 7）⟹ **可塌缩**；')
lines.append('  铁证 = `糖后标()` 已是统一出口（59 个调用点），糖区仍有 22 处判据逐字相同的手写。')
lines.append('  见 `qiyuan-jiayan\\memory\\construction\\20260919_S8-①_浮性规则清单.md`。')
lines.append('- **⑬ 闸门口径（虾米 2026-09-19 补）**：Lua「33/33」= `lua_run.py` 的 **`WHITE` 白名单 33 件**')
lines.append('  （上游 Lua 5.4 核心+标准库+解释器；**排除** `onelua.c` / `ltests` / 审计碎片 `_lh.c` 等）')
lines.append('  + 编译参数 `-D __STDC_VERSION__=199901L -D _WIN32=1 -D REG_STARTEND=1 -I compat_prelude.h -I <lua树>`；')
lines.append('  判据 = **编译成功即 OK**。zlib 同法：`ALL` = **12 件**（期望全过）+ `KNOWN_FAIL` = **3 件**')
lines.append('  （deflate/infback/inflate，同码 A9010，既存真缺陷；runner 仍编仍报，但不计入 white_list）。')
lines.append('')
lines.append('---')
lines.append('')
lines.append('## 七、相关文件')
lines.append('')
lines.append('| 文件 | 位置 | 作用 |')
lines.append('|:--|:--|:--|')
lines.append('| atlas 设计说明 | `qiyuan-jiayan\\memory\\atlas\\_README.md` | 14 表的设计意图与硬规矩 |')
lines.append('| 源登记 | `qiyuan-jiayan\\memory\\atlas\\_SOURCES.md` | 34 源（内容级 20 / 索引级 14）|')
lines.append('| 虾米启动文档 | `grok-build\\_BOOT.md` | 施工日记（**不必通读**）|')
lines.append('| 施工日志·启元侧 | `qiyuan-jiayan\\memory\\construction\\` | 846 件 |')
lines.append('| 施工日志·虾米侧 | `grok-build\\memory\\construction\\` | 298 件 |')
lines.append('| 递刀队列 | `grok-build\\_AUDIT_QUEUE.md` | 启元↔虾米交接通道 |')
lines.append('')

# ---- 5. 闸基线落盘（⑬ 表 A7 诉求: 四道闸各一份**可复算基线**）----
import time as _time
gates = {'fixed': fp, 'time': _time.strftime('%Y-%m-%d %H:%M:%S'), 'gates': {}}
gates['gates']['zh_feat'] = {'anchor_count': anchors, 'source': 'run_tests_zh.py 的 CORE_FEAT 长度',
                             'note': '刀三 (2026-10-17): 移出 2 条长期红锚 feat_rawstr_zh.c / feat_vartmpl.c；'
                                     '新锚入册前须至少过一次全量闸（该锚 PASS 且 FAIL=0）'}
try:
    _s = read(os.path.join(GB, 'scratch_gl', 'a2', 'lua_run.py'))
    _m = re.search(r'WHITE\s*=\s*\[(.*?)\]', _s, re.S)
    gates['gates']['lua'] = {'white_list': len(re.findall(r"'([^']+)'", _m.group(1))) if _m else 0,
                             'source': 'lua_run.py 的 WHITE 白名单'}
except Exception:
    gates['gates']['lua'] = {'white_list': -1, 'source': '读取失败'}
try:
    _s = read(os.path.join(GB, 'scratch_gl', 'a2', 'zlib_run.py'))
    _m = re.search(r'ALL\s*=\s*\[(.*?)\]', _s, re.S)
    _k = re.search(r'KNOWN_FAIL\s*=\s*\[(.*?)\]', _s, re.S)
    _kf = len(re.findall(r"'([^']+)'", _k.group(1))) if _k else 0
    gates['gates']['zlib'] = {'white_list': len(re.findall(r"'([^']+)'", _m.group(1))) if _m else 0,
                              'known_fail': _kf,
                              'source': 'zlib_run.py 的 ALL 白名单（KNOWN_FAIL 单列，不计入 white_list）',
                              'note': ('KNOWN_FAIL=%d 件（刀七 2026-10-17 已闭环：A9010 根因 = prelude 把 '
                                       'alloc_func/free_func 宏定义成 void* ⟹ 同语义 typedef 后 zlib 15/15）' % _kf)}
except Exception:
    gates['gates']['zlib'] = {'white_list': -1, 'source': '读取失败'}
try:
    _d = os.path.join(GB, 'scratch_gl')
    _c = sorted([f for f in os.listdir(_d) if f.startswith('git563_quick_') and f.endswith('.txt')],
                key=lambda f: os.path.getmtime(os.path.join(_d, f)))
    _s = read(os.path.join(_d, _c[-1]))
    _m = re.search(r'OK=(\d+)\s+FAIL=(\d+)\s+CRASH=(\d+)', _s)
    _t = re.search(r'total=(\d+)', _s)
    gates['gates']['git_quick'] = {'total': int(_t.group(1)) if _t else 0,
                                   'ok': int(_m.group(1)) if _m else 0,
                                   'fail': int(_m.group(2)) if _m else 0,
                                   'crash': int(_m.group(3)) if _m else 0,
                                   'source': 'scratch_gl/%s' % _c[-1],
                                   'note': ('刀二/刀八 (2026-10-17): winansi A1001 假阳修复 36/15→37/14；'
                                            'extern typedef 登记修复后 config.c 转绿 ⟹ 37/14→38/13')}
except Exception:
    gates['gates']['git_quick'] = {'source': '读取失败'}
try:
    _s = read(os.path.join(REP, 'scripts', '_srclib_fails.txt'))
    _n = len([l for l in _s.split('\n') if '[ERR]' in l])
    gates['gates']['srclib'] = {'detail_lines': _n, 'real_fail': 71,
                                'source': 'scripts/_srclib_fails.txt 的 [ERR] 行数（含分类标题行）'
                                          '；real_fail 71 = 41 缺头文件 + 26 坏文件 + 2 A4001 + 2 未声明'}
except Exception:
    gates['gates']['srclib'] = {'source': '读取失败'}
# G1.3 (2026-12-20 · 路线 v2): `-Opt` 链纳入闸表 —— 固定点与守卫判据入统一闸基线。
#   `$optExpected` / `$optFullExpected` 是 build_zh.ps1 里 -Opt / -OptFull 自举链的不动点（各自独立于 $expected）。
try:
    _bz = read(os.path.join(REP, 'scripts', 'build_zh.ps1'))
    _mo = re.search(r"^\$optExpected\s*=\s*'([0-9A-Fa-f]{8})'", _bz, re.M)
    _mf = re.search(r"^\$optFullExpected\s*=\s*'([0-9A-Fa-f]{8})'", _bz, re.M)
    gates['gates']['opt_chain'] = {
        'status': 'enabled',
        'opt_expected': _mo.group(1) if _mo else None,
        'opt_full_expected': _mf.group(1) if _mf else None,
        'source': ('scripts/build_zh.ps1（-Opt peep-only 两代收敛 %s / -OptFull 全通道两代收敛 %s；'
                   'G3.3 2026-12-20 恢复，G1.3 fallback 撤销）'
                   % (_mo.group(1) if _mo else '?', _mf.group(1) if _mf else '?')),
        'guard_criterion': 'python scripts/check_opt_guard.py --cc qcc_zh_v1.exe',
        'note': ('G3.2 (2026-12-20) 根治 -S 文本/asm_zh 不同源：文本同步() 与 发字节 记账同源 + 符号扩展字节/字 文本单点'
                 ' ⟹ 三条链（默认/peep-only/-OptFull）产物 --test rc=0 且 51 语义锚全 PASS；'
                 'CI bootstrap 运行 -Opt 与 -OptFull 两代固定点；守卫（qcc 发 `; @QCCSKIP guard` + opt_zh 整函数跳过）'
                 '仍由 guard_criterion/CI zh_chain 闸住；证据 _evidence/20261220_g32_asmzh_parity/ 与 _evidence/20261220_g33_opt_chain/')
    }
except Exception:
    gates['gates']['opt_chain'] = {'source': '读取失败'}
try:
    _GB = os.path.join(REP, 'scripts', 'gate_baselines.json')
    # ⚠ 幂等化（2026-09-19）：同输入必须同输出。time 字段若每次刷新 ⟹ 该文件**永远脏**，
    #   污染 `git status`（会掩盖真正的改动）。故：内容(fixed + gates)未变则沿用原 time。
    _old = None
    try:
        _old = json.loads(io.open(_GB, encoding='utf-8-sig').read())
    except Exception:
        _old = None
    if (_old and _old.get('fixed') == gates.get('fixed')
            and _old.get('gates') == gates.get('gates') and _old.get('time')):
        gates['time'] = _old['time']
        print('[entry] 闸基线无实质变化（沿用原时间戳 %s）' % gates['time'])
    else:
        io.open(_GB, 'w', encoding='utf-8', newline='\n').write(
            json.dumps(gates, ensure_ascii=False, indent=1))
        print('[entry] 闸基线已落盘 scripts/gate_baselines.json')
except Exception as _e:
    print('[entry] 闸基线落盘失败: %s' % _e)

# ⚠ 必须带 BOM（utf-8-sig）：本文件是**新会话第一个读的文件**，且会在 PowerShell 5.1 下被
#   Get-Content / Select-String 读。PS 5.1 遇**无 BOM 的 UTF-8** 会按 GBK 解 ⟹ 中文全乱码
#   （实测：同一份 145 行文件，PS 5.1 数出 112 行、中文成 `??`）。带 BOM 则双环境皆正确。
# ⚠ newline='' —— 关掉翻译层。否则 `newline='\r\n'` 会把字符串里已有的 `\r\n` 再翻一次
#   ⟹ `\r\r\n` ⟹ PowerShell 把每个换行数成两次（实测 146 行被数成 292 行）。
io.open(OUT, 'w', encoding='utf-8-sig', newline='').write('\r\n'.join(lines) + '\r\n')
print('[entry] 不动点=%s HEAD=%s zh-feat锚=%d 站史变量=%d' % (fp, head_rep, anchors, n_station_vars))
print('[entry] 已写入 %s (%d 行)' % (OUT, len(lines)))
