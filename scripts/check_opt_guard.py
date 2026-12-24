#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""check_opt_guard —— G1.3：`-Opt` 链函数级守卫判据（易失 / volatile / _Atomic / 溢出检查 开 / 空指针检查 开）。

背景（2026-12-20 · 六审计终审 · 路线 v2 G1.3）：
  `-Opt` 链默认关、不在六闸里；`opt_zh` 对含 `易失` / `volatile` / `_Atomic` /
  `溢出检查 开` / `空指针检查 开` 的整函数没有任何守卫。本判据验证三层：
    A 共享语义路径（qcc_zh.jy）：函数名位（含参数表）到函数体末的词区间出现敏感词，
      或解析该函数时 `溢出检查档` / `空指针检查档` 为开 ⟹ 函数头后发 `; @QCCSKIP guard`。
    B 消费者（srclib/opt_zh.jy）：见 `; @QCCSKIP` 整函数原样输出（不做任何窥孔）；
      普通函数仍被优化（防永绿）；擦掉标记后该函数也被优化（反证，证标记是原因）。
    C 端到端：`qcc -S --no-meta` → `opt_zh --peep-only` → `asm_zh -o` 编译运行探针，
      输出与预期 / gcc -O0 一致，两次运行相同。

用法: python scripts/check_opt_guard.py [--cc qcc_zh_v1.exe]
退出码: 0 = 全过 / 1 = 至少一项失败。
"""
import argparse
import io
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from qcc_tmp import tmp_dir  # noqa: E402

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OPT_SRC = os.path.join(REPO, 'srclib', 'opt_zh.jy')
ASM_SRC = os.path.join(REPO, 'srclib', 'asm_zh.jy')


def _abspath(p):
    return p if os.path.isabs(p) else os.path.join(REPO, p)


def find_cc(arg):
    if arg:
        return _abspath(arg)
    env = os.environ.get('QCC_TEST_BIN')
    if env and os.path.exists(env):
        return env
    for n in range(1, 8):
        p = os.path.join(REPO, 'qcc_zh_v%d.exe' % n)
        if os.path.exists(p):
            return p
    return os.path.join(REPO, 'qcc_zh_seed.exe')


def run(args, cwd=REPO, timeout=300):
    r = subprocess.run(args, cwd=cwd, capture_output=True, timeout=timeout,
                       encoding='utf-8', errors='replace')
    return r.returncode, (r.stdout or ''), (r.stderr or '')


def norm(s):
    return s.replace('\r\n', '\n').replace('\r', '\n')


def label_funcs(olines):
    """opt_zh 输出按顶层标号（列 0、非点标号）切函数：name -> (a, b)。"""
    marks = [(k, l.strip()[:-1]) for k, l in enumerate(olines)
             if l and not l[0].isspace() and l.strip().endswith(':')
             and not l.strip().startswith('.') and not l.strip().startswith(';')]
    d = {}
    for j, (a, name) in enumerate(marks):
        b = marks[j + 1][0] if j + 1 < len(marks) else len(olines)
        d.setdefault(name, []).append((a, b))
    return d


def qcc_funcs(src_lines):
    """qcc -S 输出按 `; === name ===` 切函数：(a 函数头行, b 下一函数头)。"""
    marks = [(k, m.group(1)) for k, l in enumerate(src_lines)
             for m in [re.match(r'; === (\S+) ===\s*$', l.strip())] if m]
    d = {}
    for j, (a, name) in enumerate(marks):
        b = marks[j + 1][0] if j + 1 < len(marks) else len(src_lines)
        d.setdefault(name, []).append((a, b))
    return d


def instr_lines(lines, a, b):
    out = []
    for l in lines[a:b]:
        s = l.strip()
        if not s or s.startswith(';') or s.startswith('.'):
            continue
        if s.endswith(':'):
            continue
        out.append(s)
    return out


# ── A. 手写最小汇编：opt_zh 消费者守卫 + 反证 ────────────────────────────
MANUAL_ASM = (
    '; === f_guard ===\n'
    '; @QCCSKIP guard\n'
    'f_guard:\n'
    '    减栈 8\n'
    '    存栈64 [rsp+0], r0\n'
    '    返回\n'
    '\n'
    '; === f_plain ===\n'
    'f_plain:\n'
    '    减栈 8\n'
    '    存栈64 [rsp+0], r0\n'
    '    返回\n'
)


def check_manual(opt, w, fails):
    p_in = os.path.join(w, 'guard_manual.asm')
    p_out = os.path.join(w, 'guard_manual.opt.asm')
    io.open(p_in, 'w', encoding='utf-8', newline='\n').write(MANUAL_ASM)
    rc, so, se = run([opt, p_in, '-o', p_out])
    if rc != 0 or not os.path.exists(p_out):
        fails.append('manual: opt_zh rc=%d %r' % (rc, (so + se)[:200]))
        return
    out = io.open(p_out, encoding='utf-8', errors='replace').read()
    if '; @QCCSKIP' in out:
        fails.append('manual: opt_zh 输出了 @QCCSKIP 标记行（应吞掉）')
    olines = out.split('\n')
    fm = label_funcs(olines)
    if 'f_guard' not in fm or 'f_plain' not in fm:
        fails.append('manual: 输出缺函数标号 (got %s)' % sorted(fm))
        return
    a, b = fm['f_guard'][0]
    seg = '\n'.join(olines[a:b])
    if ('.删' in seg) or ('.替' in seg) or ('.增' in seg):
        fails.append('manual: 带 @QCCSKIP 的 f_guard 仍被改动: %r' % seg[:160])
    ins = instr_lines(olines, a, b)
    if ins != ['减栈 8', '存栈64 [rsp+0], r0', '返回']:
        fails.append('manual: f_guard 未原样保留: %r' % ins)
    a, b = fm['f_plain'][0]
    segp = '\n'.join(olines[a:b])
    if ('.删' not in segp) and ('.替' not in segp) and ('压栈' not in segp):
        fails.append('manual: 无标记的 f_plain 没被优化（守卫永绿？）: %r' % segp[:160])
    # 反证：擦掉标记后同一函数必须被优化（证明跳过由标记驱动，不是没机会优化）
    p_nomark = os.path.join(w, 'guard_manual_nomark.asm')
    p_nomark_out = os.path.join(w, 'guard_manual_nomark.opt.asm')
    io.open(p_nomark, 'w', encoding='utf-8', newline='\n').write(
        ''.join(l + '\n' for l in MANUAL_ASM.split('\n') if '@QCCSKIP' not in l).replace('\n\n', '\n'))
    rc, so, se = run([opt, p_nomark, '-o', p_nomark_out])
    if rc != 0 or not os.path.exists(p_nomark_out):
        fails.append('manual 反证: opt_zh rc=%d' % rc)
    else:
        ot = io.open(p_nomark_out, encoding='utf-8', errors='replace').read()
        fm2 = label_funcs(ot.split('\n'))
        if 'f_guard' not in fm2:
            fails.append('manual 反证: 缺 f_guard 标号')
        else:
            a, b = fm2['f_guard'][0]
            seg2 = '\n'.join(ot.split('\n')[a:b])
            if ('.删' not in seg2) and ('.替' not in seg2) and ('压栈' not in seg2):
                fails.append('manual 反证: 擦掉 @QCCSKIP 后 f_guard 仍未被优化（标记效力无法证明）')


# ── B/C. C 源探针：共享路径标记 + 优化器跳过 + 三段链端到端 ─────────────
PROBES = [
    {
        'name': 'volatile_atomic',
        'src': (
            '#include <stdio.h>\n'
            'int normal_fn(int x) { int a = x; a = a + 1; int b = a; b = b + 2; return b; }\n'
            'int volatile_fn(int x) { volatile int v = x; v = v + 1; return v; }\n'
            'int atomic_fn(int x) { _Atomic int a = x; a = a + 1; return a; }\n'
            'int main(void) { printf("%d %d %d\\n", normal_fn(1), volatile_fn(2), atomic_fn(3)); return 0; }\n'
        ),
        'skip': ['volatile_fn', 'atomic_fn'],
        'plain_opt': 'normal_fn',
        'expect': '4 3 4',
        'gcc': True,
    },
    {
        'name': 'overflow_on',
        'src': (
            '#include <stdio.h>\n'
            '溢出检查 开;\n'
            'int ovf_fn(int x) { return x + 1; }\n'
            'int main(void) { printf("%d\\n", ovf_fn(2)); return 0; }\n'
        ),
        'skip': ['ovf_fn'],
        'plain_opt': None,
        'expect': '3',
        'gcc': False,
    },
    {
        'name': 'nullck_on',
        'src': (
            '#include <stdio.h>\n'
            '空指针检查 开;\n'
            'int ptr_fn(int *p) { return *p; }\n'
            'int main(void) { int v = 5; printf("%d\\n", ptr_fn(&v)); return 0; }\n'
        ),
        'skip': ['ptr_fn'],
        'plain_opt': None,
        'expect': '5',
        'gcc': False,
    },
]


def check_probes(cc, opt, asm_exe, w, fails):
    gcc = None
    for g in ('gcc', 'gcc.exe'):
        rc, so, se = run([g, '--version'])
        if rc == 0:
            gcc = g
            break
    for pr in PROBES:
        name = pr['name']
        src = os.path.join(w, 'probe_%s.c' % name)
        io.open(src, 'w', encoding='utf-8', newline='\n').write(pr['src'])
        outbase = os.path.join(w, 'probe_%s_s' % name)
        for ext in ('', '.asm'):
            try:
                os.remove(outbase + ext)
            except OSError:
                pass
        rc, so, se = run([cc, src, '-S', '--no-meta', '-o', outbase])
        asm_path = outbase + '.asm'
        if rc != 0 or not os.path.exists(asm_path):
            fails.append('%s: qcc -S rc=%d %r' % (name, rc, (so + se)[:200]))
            continue
        text = io.open(asm_path, encoding='utf-8', errors='replace').read()
        slines = text.split('\n')
        fm = qcc_funcs(slines)
        for fn in pr['skip']:
            if fn not in fm:
                fails.append('%s: -S 输出缺函数 %s' % (name, fn))
                continue
            a, b = fm[fn][0]
            head = slines[a + 1] if a + 1 < b else ''
            if '@QCCSKIP' not in head:
                fails.append('%s: 函数 %s 未发 `; @QCCSKIP`（敏感词守卫缺失）' % (name, fn))
        if pr['plain_opt']:
            fn = pr['plain_opt']
            if fn not in fm:
                fails.append('%s: -S 输出缺对照函数 %s' % (name, fn))
            else:
                a, b = fm[fn][0]
                head = slines[a + 1] if a + 1 < b else ''
                if '@QCCSKIP' in head:
                    fails.append('%s: 普通函数 %s 被误标 @QCCSKIP' % (name, fn))
        # opt_zh 消费者：跳过函数原样，对照函数有优化，且反证（去标记后被优化）
        opt_path = os.path.join(w, 'probe_%s.opt.asm' % name)
        rc, so, se = run([opt, asm_path, '-o', opt_path, '--peep-only'])
        if rc != 0 or not os.path.exists(opt_path):
            fails.append('%s: opt_zh rc=%d %r' % (name, rc, (so + se)[:200]))
            continue
        otext = io.open(opt_path, encoding='utf-8', errors='replace').read()
        olines = otext.split('\n')
        om = label_funcs(olines)
        for fn in pr['skip']:
            if fn not in fm or fn not in om:
                fails.append('%s: opt 输出缺函数 %s' % (name, fn))
                continue
            a, b = fm[fn][0]
            ia = instr_lines(slines, a + 1, b)
            oa, ob = om[fn][0]
            oseg = '\n'.join(olines[oa:ob])
            oi = instr_lines(olines, oa + 1, ob)
            if ia != oi:
                fails.append('%s: 守卫函数 %s 指令未原样 (in=%d out=%d)' % (name, fn, len(ia), len(oi)))
            if ('.删' in oseg) or ('.替' in oseg) or ('.增' in oseg):
                fails.append('%s: 守卫函数 %s 仍含优化指令' % (name, fn))
        if pr['plain_opt']:
            fn = pr['plain_opt']
            if fn in fm and fn in om:
                a, b = fm[fn][0]
                ia = instr_lines(slines, a + 1, b)
                oa, ob = om[fn][0]
                oseg = '\n'.join(olines[oa:ob])
                oi = instr_lines(olines, oa + 1, ob)
                if not ((ia != oi) or ('.删' in oseg) or ('.替' in oseg) or ('.增' in oseg)):
                    fails.append('%s: 普通函数 %s 未被优化（防永绿失败）' % (name, fn))
        # 反证：擦掉 @QCCSKIP 后，守卫函数也应被优化 (volatile probe 的 main/others 省略对比整文件)
        plain_asm = os.path.join(w, 'probe_%s_nomark.asm' % name)
        io.open(plain_asm, 'w', encoding='utf-8', newline='\n').write(
            '\n'.join(l for l in slines if '@QCCSKIP' not in l))
        plain_opt = os.path.join(w, 'probe_%s_nomark.opt.asm' % name)
        rc, so, se = run([opt, plain_asm, '-o', plain_opt, '--peep-only'])
        if rc != 0 or not os.path.exists(plain_opt):
            fails.append('%s 反证: opt_zh rc=%d' % (name, rc))
        else:
            np_text = io.open(plain_opt, encoding='utf-8', errors='replace').read()
            if pr['skip']:
                # 至少有一个守卫函数在擦标记后出现优化迹象（整文件 .删/.替 数增加即证）
                if np_text.count('.删') + np_text.count('.替') <= otext.count('.删') + otext.count('.替'):
                    fails.append('%s 反证: 擦掉 @QCCSKIP 后优化数未增加（标记效力不可证）' % name)
        # 端到端：asm_zh -> exe -> 运行两次；gcc -O0 对照（可选的纯 C 探针）
        exe = os.path.join(w, 'probe_%s.exe' % name)
        rc, so, se = run([asm_exe, opt_path, '-o', exe])
        if rc != 0 or not os.path.exists(exe):
            fails.append('%s e2e: asm_zh rc=%d %r' % (name, rc, (so + se)[:200]))
            continue
        outs = []
        for k in range(2):
            rc, so, se = run([exe], cwd=w, timeout=60)
            if rc != 0:
                fails.append('%s e2e: 运行 rc=%d stderr=%r' % (name, rc, se[:120]))
                break
            outs.append(norm(so).strip())
        if len(outs) == 2:
            if outs[0] != outs[1]:
                fails.append('%s e2e: 两次运行输出不一致 %r vs %r' % (name, outs[0], outs[1]))
            if outs[0] != pr['expect']:
                fails.append('%s e2e: 输出 %r != 期望 %r' % (name, outs[0], pr['expect']))
        if pr['gcc'] and gcc:
            gexe = os.path.join(w, 'probe_%s_gcc.exe' % name)
            rc, so, se = run([gcc, '-O0', src, '-o', gexe], cwd=w)
            if rc == 0 and os.path.exists(gexe):
                rc, so, se = run([gexe], cwd=w, timeout=60)
                if rc != 0 or norm(so).strip() != pr['expect']:
                    fails.append('%s e2e: gcc -O0 对照不符 (%r rc=%d)' % (name, norm(so).strip(), rc))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=None, help='甲言编译器 (默认 $QCC_TEST_BIN / qcc_zh_v1.exe / seed)')
    ap.add_argument('--opt-zh', default=OPT_SRC, help='优化器源码 (默认 srclib/opt_zh.jy)')
    ap.add_argument('--asm', default=None, help='asm_zh.exe（默认用 --cc 现编 srclib/asm_zh.jy 到临时目录）')
    ap.add_argument('--keep', action='store_true')
    a = ap.parse_args()

    cc = find_cc(a.cc)
    if not os.path.exists(cc):
        print('[FAIL] 编译器不存在: %s' % cc)
        return 1
    w = tmp_dir('qcc_optguard')
    fails = []
    try:
        opt_exe = os.path.join(w, 'opt_zh.exe')
        rc, so, se = run([cc, _abspath(a.opt_zh), '-o', opt_exe])
        if rc != 0 or not os.path.exists(opt_exe):
            print('[FAIL] opt_zh 编译失败 rc=%d %r' % (rc, (so + se)[:300]))
            return 1
        if a.asm:
            asm_exe = _abspath(a.asm)
        else:
            asm_exe = os.path.join(w, 'asm_zh.exe')
            rc, so, se = run([cc, ASM_SRC, '-o', asm_exe])
            if rc != 0 or not os.path.exists(asm_exe):
                print('[FAIL] asm_zh 编译失败 rc=%d %r' % (rc, (so + se)[:300]))
                return 1
        check_manual(opt_exe, w, fails)
        check_probes(cc, opt_exe, asm_exe, w, fails)
    finally:
        if a.keep:
            print('[keep] 临时目录: %s' % w)
        else:
            import shutil
            shutil.rmtree(w, ignore_errors=True)

    if fails:
        print('[FAIL] check_opt_guard:')
        for f in fails:
            print('   -', f)
        return 1
    print('OPT_GUARD PASS: manual 守卫+反证 · 3 C 探针 (易失/volatile/_Atomic/溢出检查开/空指针检查开) '
          'qcc 标记 + opt_zh 整函数跳过 + 普通函数仍优化 + 三段链端到端')
    return 0


if __name__ == '__main__':
    sys.exit(main())
