# -*- coding: utf-8 -*-
"""分类普查判据器（镜像判据 × 出厂工具 两路互证；覆盖 9 条 pass）

做法（两条独立路径互证，非循环）：
  (甲) **驱动出厂工具**：跑 `opt_zh <in.asm> -o <out.asm>`，解析其收尾行的**逐类计数**。
  (乙) **镜像判据独立复算**：按 9 条 pass 的判据在**输入**上重新数一遍。
  ⟹ 断言「(乙) 逐类计数 == (甲) 出厂工具逐类计数」（逐类，不是只看总量）。

注：自「实测缩短量通道」落地后，优化器**不再输出任何字节常量**（`.缩 N`/`.缩总` 已删），
    缩短量一律由汇编器对 `.删`/`.替` 干跑实测 ⟹ 本判据只管**条数**对账，字节对账见
    `scripts/check_opt_per_pass.py`（逐类「产物 .text 差值 == 汇编器自报量」）。

用法: python scripts/check_opt_census.py [<in.asm>] [--selftest]
退出码: 0 = 逐类一致 ; 1 = 不一致

2026-12-23（ROAD-20261223-OPT-CENSUS-STALE 根治）口径：本判据 只对账「旧 ①–⑨ 类」的镜像判据 × 出厂工具；
G6.x 中端/新 pass（装填融合/载符扩/载移折/移符折/压栈折/比帧折/载重取… 以及 重取扫/门45/G-DCE 等预扫）会
抢先改写 旧类 的输入形态（例：`取栈64 rX,[rsp+0]` 被重取扫先删 ⟹ 旧 ② 计数 0；`移动 r0,K` 被装填融合先折），
故 全开通道 上镜像与工具计数天然漂移（G6.x 后的既有老化）。修法 = 驱动默认出厂工具时**自动隔离**所有可关的
中端/新 pass（从 opt_zh.jy 源码提取 `--no-<X>`；旧 ①–⑨ 开关 `--no-1..9` 保留开，`--no-cfg/--no-live` 为
必需 pass 不可关）⟹ 在与镜像同口径的隔离通道里逐类互证。新 pass 的隔离/产物差/全开计数分别由
check_opt_gate6.py / check_opt_per_pass.py / check_opt_switches.py 覆盖。`--opt <其他 exe>`（负控入口）不附加隔离开关。
"""
import io, os, re, sys, collections, subprocess
import qcc_tmp  # noqa: F401  —— 引入子进程超时护栏（ORD-122）
sys.stdout.reconfigure(encoding='utf-8', errors='replace')

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
OPT = 'opt_zh.exe'
# R821: 负控入口 —— 指向改动前的优化器时必须变红。
if '--opt' in sys.argv: OPT = sys.argv[sys.argv.index('--opt') + 1]
CLS = ['栈spill', '栈合并', '抵消对', '不可达跳转', '不可达返回', '复制传播', '跳落到下一行', '帧栈存取同址', '死值写覆盖', '零栈调整']
NUM = {'rax': 0, 'rcx': 1, 'rdx': 2, 'rbx': 3, 'rsp': 4, 'rbp': 5, 'rsi': 6, 'rdi': 7,
       'eax': 0, 'ecx': 1, 'edx': 2, 'ebx': 3, 'esp': 4, 'ebp': 5, 'esi': 6, 'edi': 7,
       'al': 0, 'cl': 1, 'dl': 2, 'bl': 3, 'ax': 0, 'cx': 1, 'dx': 2, 'bx': 3,
       'sp': 4, 'bp': 5, 'si': 6, 'di': 7}
PURE = ('移动', '移即', '移64', '移32', '取帧32', '取帧64', '取栈32', '取栈64',
        '取静32', '取静64', '取静址', '取帧址', '零扩展', '零扩展32', '零扩展64',
        '符号扩展', '符号扩展64', '符号扩展字节', '取静零8', '取静符8', '取静零16', '取静符16')
COND = ('为零跳', '非零跳', '非负跳', '非溢出跳', '负跳', '大跳', '小跳', '溢跳', '不溢跳',
        '奇跳', '偶跳', '大于等跳', '小于等跳', '高于等跳', '低于跳', '高于跳')


def regno(t):
    t = t.strip().strip('[]').strip()
    for s in ('+', '-', '*'):
        t = t.split(s)[0]
    t = t.strip()
    if t == 'rip':
        return 16                      # 伪寄存器：不是 GPR，也不是「认不出的写法」
    m = re.match(r'^r(\d+)[bwd]?$', t)     # r8b / r8w / r8d 与 r8 同号
    return int(m.group(1)) if m else NUM.get(t, -1)


def reg_shape(t):
    """寄存器命名空间 = r/e + (数字|小写字母)。别的字母串是**符号**（.L410 / STR18 / FN）"""
    if len(t) < 2 or t[0] not in 're':
        return False
    return t[1].isdigit() or t[1].islower()


def mentions(seg, want):
    for t in re.split(r'[,\s\[\]\+\-\*]+', seg):
        if not t:
            continue
        r = regno(t)
        if r == want:
            return True
        if r < 0 and reg_shape(t):
            return True
    return False


def toks(t):
    p = t.split(' ', 1)
    return [x for x in re.split(r'[,\s]+', p[1]) if x] if len(p) > 1 else []


def mirror(lines):
    """镜像判据：独立于出厂工具，按 8 条 pass 的判据重新数一遍"""
    c = collections.Counter()
    n = len(lines)
    k = 0
    while k < n:
        a = lines[k]
        b = lines[k + 1] if k + 1 < n else ''
        b2 = lines[k + 2] if k + 2 < n else ''
        done = False
        # ① 减栈 8 + 存栈64 [rsp+0], rX
        if a == '减栈 8' and b.startswith('存栈64 [rsp+0], '):
            c['栈spill'] += 1; k += 2; done = True
        # ② 取栈64 rX,[rsp+0] + 加栈 8
        if not done and a.startswith('取栈64 ') and a.endswith(', [rsp+0]') and b == '加栈 8':
            c['栈合并'] += 1; k += 2; done = True
        # ③ 加栈 N + 减栈 N（操作数逐字同）
        if not done and a.startswith('加栈 ') and b.startswith('减栈 ') \
                and a.split(' ', 1)[1].strip() == b.split(' ', 1)[1].strip():
            c['抵消对'] += 1; k += 2; done = True
        # ⑨ 零栈调整：整行 逐字 `加栈 0` / `减栈 0`（工具侧 该 pass 在 ③ 后，镜像同序）
        if not done and (a == '加栈 0' or a == '减栈 0'):
            c['零栈调整'] += 1; k += 1; done = True
        # ④ 跳转 X + 跳转/返回
        if not done and a.startswith('跳转 '):
            if b.startswith('跳转 '):
                c['不可达跳转'] += 1; k += 2; done = True
            elif b == '返回':
                c['不可达返回'] += 1; k += 2; done = True
        # ⑤ 移64/移32 rX,rY / rZ,rX / rX,存（第三行须纯写 rX 且不读 rX）
        if not done and (a.startswith('移64 ') or a.startswith('移32 ')) and k + 2 < n:
            op = '移64 ' if a.startswith('移64 ') else '移32 '
            if b.startswith(op) and b2.startswith(op):
                r1, r2, r3 = toks(a), toks(b), toks(b2)
                if len(r1) >= 2 and len(r2) >= 2 and len(r3) >= 2 and r2[1] == r1[0] and r3[0] == r1[0]:
                    xn = regno(r1[0])
                    if xn >= 0 and not r3[0].startswith('[') and regno(r3[0]) == xn \
                            and not mentions(r3[1], xn):
                        c['复制传播'] += 1; k += 2; done = True
        # ⑥ 跳转类 + 紧跟其后标号（目标标号唯一）
        if not done and k + 1 < n:
            mn = a.split(' ', 1)[0]
            jl = 5 if mn == '跳转' else (2 if mn == '跳转短' else (6 if mn in COND else 0))
            if jl:
                tg = a.split(' ', 1)[1].strip() if ' ' in a else ''
                if tg and b == tg + ':':
                    c['跳落到下一行'] += 1; k += 2; done = True
        # ⑫ 算术-立即数 融合（R880）: 压栈 r0 / 移动 r0,K / 弹栈 rX / op rX,r0 / 移32 r0,rX
        if not done and k + 4 < n:
            if a == '压栈 r0' and (b.startswith('移动 r0, ') or b.startswith('移即 r0, ')) \
                    and b2.startswith('弹栈 '):
                kk = b.split(', ', 1)[1] if ', ' in b else ''
                xs = b2.split(' ', 1)[1] if ' ' in b2 else ''
                a3 = lines[k + 3] if k + 3 < n else ''
                a4 = lines[k + 4] if k + 4 < n else ''
                if kk.lstrip('-').isdigit() and xs and a3.split(' ', 1)[0] in (
                        '加', '减', '与', '或', '异或', '加64', '减64', '与64', '或64', '异或64'):
                    t3 = toks(a3)
                    if len(t3) >= 2 and t3[0] == xs and t3[1] == 'r0' and (
                            a4.startswith('移32 ') or a4.startswith('移64 ')):
                        t4 = toks(a4)
                        if len(t4) >= 2 and t4[0] == 'r0' and t4[1] == xs:
                            c['算术立即融合'] += 1; k += 5; done = True
        # ⑪ 比较-分支 融合（R880）
        if not done and k + 7 < n:
            if a.startswith('压栈 ') and (b.startswith('移动 r0, ') or b.startswith('移即 r0, ')) \
                    and b2.startswith('弹栈 '):
                a3 = lines[k + 3] if k + 3 < n else ''
                a4 = lines[k + 4] if k + 4 < n else ''
                a5 = lines[k + 5] if k + 5 < n else ''
                a6 = lines[k + 6] if k + 6 < n else ''
                a7 = lines[k + 7] if k + 7 < n else ''
                kk = b.split(', ', 1)[1] if ', ' in b else ''
                bs = b2.split(' ', 1)[1] if ' ' in b2 else ''
                if kk.lstrip('-').isdigit() and a3.startswith('比较 ') and a4.startswith('置') \
                        and a4.endswith(' al') and a5 == '零扩展 eax, al' and a6 == '测试 r0, r0' \
                        and a7.startswith('为零跳 '):
                    t3 = toks(a3)
                    if len(t3) >= 2 and t3[0] == bs and t3[1] == 'r0':
                        c['比较分支融合'] += 1; k += 8; done = True
        # ⑦ 存<族><宽> [mem], rX + 取<族><宽> rY, [mem]（逐字同址）
        if not done and k + 1 < n:
            m1 = re.match(r'^存(帧|栈)(32|64) (\[[^\]]+\]), (r\d+)$', a)
            m2 = re.match(r'^取(帧|栈)(32|64) (r\d+), (\[[^\]]+\])$', b)
            if m1 and m2 and m1.group(1) == m2.group(1) and m1.group(2) == m2.group(2) \
                    and m1.group(3) == m2.group(4):
                c['帧栈存取同址'] += 1; k += 2; done = True
        # ⑧ 死值写覆盖：mov 类写 rX 紧跟「纯写 rX 且不读 rX」
        if not done and k + 1 < n:
            mnn = a.split(' ', 1)[0]
            if mnn in ('移动', '移即', '移64', '移32') and b and not b.endswith(':'):
                if b.split(' ', 1)[0] in PURE:
                    ta, tb = toks(a), toks(b)
                    if ta and tb and not tb[0].startswith('['):
                        xn = regno(ta[0])
                        if xn >= 0 and regno(tb[0]) == xn and len(tb) >= 2 and not mentions(tb[1], xn):
                            c['死值写覆盖'] += 1; k += 1; done = True
        if not done:
            k += 1
    return c


def _iso_flags():
    """从 opt_zh.jy 源码提取全部可关的 `--no-<X>`（排除旧 ①–⑨ 的 bitmask 1..9 与必需 pass cfg/live）—— 隔离通道 = 镜像口径。"""
    try:
        src = io.open(os.path.join(ROOT, 'srclib', 'opt_zh.jy'), encoding='utf-8', errors='replace').read()
    except Exception:
        return []
    names = re.findall(r'strcmp\(argv\[i\], "--no-([A-Za-z0-9]+)"\)', src)
    keep_off = {'1', '2', '3', '4', '5', '6', '7', '8', '9', 'cfg', 'live'}
    return ['--no-' + n for n in names if n not in keep_off]

ISO_FLAGS = _iso_flags()

def tool_counts(p):
    cmd = [OPT, p, '-o', p + '.out']
    if os.path.abspath(OPT) == os.path.join(ROOT, 'opt_zh.exe') and ISO_FLAGS:
        cmd += ISO_FLAGS
    r = subprocess.run(cmd, capture_output=True)
    o = (r.stdout + r.stderr).decode('utf-8', 'replace')
    m = re.search(r'优化 \d+ 处 \[([^\]]*)\]', o)
    if not m:
        return None, o
    return [int(x) for x in re.findall(r'(\d+)', m.group(1))], o


def check(p, tag):
    lines = [l.strip(' \t\r') for l in io.open(p, encoding='utf-8', errors='replace').read().split('\n')]
    lines = [l for l in lines if not l.startswith('; @')]   # 元数据 附录 行 不参与 镜像（工具 会 剥离）
    mir = mirror(lines)
    # 工具也跑**去附录**的同一份文本：镜像不建模 LSP/块级 pass，带元数据时 ⑦ 会被行动区挡掉
    # （2026-11-04 D6D5 实测 443 vs 441）⟹ 两边同口径。
    p2 = p + '.nometa.asm'
    io.open(p2, 'w', encoding='utf-8', newline='\n').write('\n'.join(lines) + '\n')
    nums, o = tool_counts(p2)
    if nums is None:
        print('  [FAIL] %s: 未取到出厂工具分类计数' % tag); return ['工具计数缺失']
    fails = []
    print('  %-10s %s' % (tag, o.strip().split('优化')[-1][:100] if '优化' in o else o[:80]))
    print('    %-16s %8s %8s' % ('pass 类', '镜像判据', '出厂工具'))
    for i2, cls in enumerate(CLS):
        mi, ti = mir.get(cls, 0), (nums[i2] if i2 < len(nums) else -1)
        flag = '' if mi == ti else '  ★不一致'
        print('    %-16s %8d %8d%s' % (cls, mi, ti, flag))
        if mi != ti:
            fails.append('%s/%s: 镜像 %d vs 工具 %d' % (tag, cls, mi, ti))
    return fails


if '--selftest' in sys.argv:
    trigger = ('_入口:\n'
               '    减栈 8\n    存栈64 [rsp+0], r0\n'
               '    取栈64 r0, [rsp+0]\n    加栈 8\n'
               '    加栈 24\n    减栈 24\n'
               '    跳转 .La\n    跳转 .Lb\n    跳转 .Lc\n    返回\n'
               '    移64 r2, r3\n    移64 r4, r2\n    移64 r2, r1\n'
               '    跳转 .Ld\n.Ld:\n'
               '    存帧64 [rbp-8], r0\n    取帧64 r3, [rbp-8]\n'
               '    移动 r0, 77\n    移64 r0, r1\n'
               '    移动 r0, 9\n    加 r0, 3\n'          # ⑧ 负向（读-改-写）
               '    移动 r5, 3\n    移64 r5, [rbp-8]\n'  # ⑧ 负向（别名）
               '.La:\n.Lb:\n.Lc:\n    返回\n')
    p = os.path.join('build', '_census_selftest.asm')
    io.open(p, 'w', encoding='utf-8', newline='\n').write(trigger)
    print('== check_opt_census --selftest（8 类全覆盖触发输入）==')
    fails = check(p, 'selftest')
    # 期望：触发输入里每类各命中 1 次；⑧ 命中 2 次（`移动 r0,77`+`移64 r0,r1` 与 `移64 r0,r1`+`移动 r0,9` 各一对）
    exp = dict(zip(CLS, [1, 1, 1, 1, 1, 1, 1, 1, 2]))
    lines = [l.strip(' \t\r') for l in io.open(p, encoding='utf-8', errors='replace').read().split('\n')]
    mir = mirror(lines)
    for cls, want in exp.items():
        if mir.get(cls, 0) != want:
            fails.append('selftest/镜像 %s = %d（期望 %d）' % (cls, mir.get(cls, 0), want))
    print('== 结果: %s ==' % ('逐类一致 + 8 类各命中 1 次 ✓' if not fails else 'FAIL=%d' % len(fails)))
    for f in fails:
        print('   -', f)
    sys.exit(0 if not fails else 1)

SRC = sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith('-') else os.path.join('build', 'opt_census', 'Z.exe.asm')
if not os.path.exists(SRC):
    # R821e: 原 默认输入 = build/opt_t10b/Z.exe.asm（未跟随仓，清理 build/ 后 ⇹ 假红/SKIP）。
    # 改为 **当场 用 仓内源 编出** asm（输入随仓走，不再依赖 历史工作目录）。
    os.makedirs(os.path.join('build', 'opt_census'), exist_ok=True)
    _cc = os.path.join(ROOT, 'qcc_zh_v2.exe')
    _s = os.path.join(ROOT, 'scripts', 'probe', 'ir_cfg_probe.c')
    _o = os.path.join('build', 'opt_census', 'Z.exe')
    _r = subprocess.run([_cc, '-S', _s, '-o', _o], capture_output=True)
    if _r.returncode != 0 or not os.path.exists(_o + '.asm'):
        print('[FAIL] 无法生成输入 asm（qcc -S rc=%d）' % _r.returncode); sys.exit(1)
    SRC = _o + '.asm'
    print('[gen] 输入 asm 已从仓内源生成: %s' % SRC)
print('== 优化器分类普查（镜像判据 × 出厂工具 逐类互证）==')
fails = check(SRC, 'corpus')
print('== 结果: %s ==' % ('逐类一致（分类统计可复算）' if not fails else 'FAIL=%d' % len(fails)))
for f in fails:
    print('   -', f)
sys.exit(0 if not fails else 1)
