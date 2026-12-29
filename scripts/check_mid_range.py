#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""check_mid_range —— P2-A B-5 判据：保守值域/区间分析（循环界/trip 推导 · 归纳区间 · 仿射区间 · 可证非零除数 · 边界值）（2026-12-29 · 虾米）。

口径（施工表 v2 · P2-A B-5）：
  * 解析后 `域析建()`（纯事实分析，不改任何发射；QCC_DBG_RANGE=1 才输出 `[RNG]` 行）：
      - 计数循环：while/for 归一 `节点_循环节`（子0 条件 `i < N` 或 `i <= N`，N 常量[帧汇]；子1 体）；
        归纳步 = 体内恰一次 `i = i + 1`（不在条件分支/嵌套内）；初始化 = 前一条语句 `i = c` / `int i = c`（for 剩联块内）。
        → `[RNG] loop fn=<f> var=<v> sgn=<s|u> init=<c> bound=<N> lo=<lo> hi=<hi> trip=<t> exact=1 noovf=1`；
        trip 边界（c>=N → trip=0；c=0,N=1 → trip=1）保守给 exact=1；无初始化的 while → `exact=0`（不给 trip 区间）。
      - 仿射区间：体内 `x = i ± C`（C 常量）由归纳区间算 → `[RNG] range fn=<f> var=<x> lo=<l> hi=<h>`（32 位有符号范围内才登记）。
      - 可证非零除数：`节值表==除(42)/取余(43)` → 分母 常量非 0 / 分母 变量或 `i ± C` 区间不含 0 →
        `[RNG] divok fn=<f> c=<C> nonzero=1` / `[RNG] divok fn=<f> var=<v> nonzero=1`；否则 nonzero=0（保守不证）。
      - 拒绝（fail-closed）：变量界 `looprej reason=varbound`；降序/非 `<`/`<=` → `reason=down`；步长≠1 或多写/条件内写 → `reason=step`；
        无初值不拒但 `exact=0`。
  * 不直接删除/新增任何检查；`-O0/-O1/-O2` 输出/rc == gcc；未设 env 无 `[RNG]` 输出。
探针：SRC_MAIN（for i<10 → trip=10；x=i+3 → [3,12]；while i=2;i<10 → trip=8；i=0;i<0 → trip=0；i=0;i<1 → trip=1；
  j=1;j<6，100/(j+1) → divok var=j nonzero=1；n/7, n%13 → divok c=7/13 nonzero=1）与 SRC_NEG（变量界/降序/步长/条件内写 → looprej；
  n/y → divok var=y nonzero=0）。
退出码: 0 = PASS / 1 = RED
"""
import argparse
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from qcc_codegen import ENV_VAR as _QCGEN  # noqa: E402
from qcc_tmp import tmp_dir  # noqa: E402

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RT = os.path.join(REPO, 'srclib', 'qcc_rt.c')

SRC_MAIN = r'''#include <stdio.h>
int main(void) {
    int i, j, x = 0, s = 0;
    int n = 7, y = 3;
    for (i = 0; i < 10; i = i + 1) { s += i; x = i + 3; }
    s += n / 7 + n % 13;
    for (j = 1; j < 6; j = j + 1) { s += 100 / (j + 1); }
    i = 2;
    while (i < 10) { s += i; i = i + 1; }
    i = 0;
    while (i < 1) { i = i + 1; }
    i = 0;
    while (i < 0) { i = i + 1; }
    s += n / y;
    printf("%d %d %d %d\n", s, x, i, j);
    return 0;
}
'''

SRC_NEG = r'''#include <stdio.h>
int main(void) {
    int i, n = 5, s = 0;
    int y = 3;
    for (i = 0; i < n; i = i + 1) { s += i; }
    i = 5;
    while (i > 0) { i = i + 1; }
    for (i = 0; i < 10; i = i + 2) { s += i; }
    for (i = 0; i < 10; i = i + 1) { if (i == 3) i = i + 1; }
    s += n / y;
    printf("%d\n", s);
    return 0;
}
'''

RX_LOOP = re.compile(r'\[RNG\]\s+loop\s+fn=(\S+)\s+var=(\S+)\s+sgn=(\S+)\s+init=(-?\d+)\s+bound=(-?\d+)\s+lo=(-?\d+)\s+hi=(-?\d+)\s+trip=(-?\d+)\s+exact=(\d+)\s+noovf=(\d+)')
RX_LOOPNI = re.compile(r'\[RNG\]\s+loop\s+fn=(\S+)\s+var=(\S+)\s+sgn=(\S+)\s+bound=(-?\d+)\s+exact=0')
RX_LOOPREJ = re.compile(r'\[RNG\]\s+looprej\s+fn=(\S+)\s+reason=(\S+)')
RX_RANGE = re.compile(r'\[RNG\]\s+range\s+fn=(\S+)\s+var=(\S+)\s+lo=(-?\d+)\s+hi=(-?\d+)')
RX_DIVC = re.compile(r'\[RNG\]\s+divok\s+fn=(\S+)\s+c=(-?\d+)\s+nonzero=(\d+)')
RX_DIVV = re.compile(r'\[RNG\]\s+divok\s+fn=(\S+)\s+var=(\S+)\s+nonzero=(\d+)')


def clean_env():
    e = dict(os.environ)
    for k in (_QCGEN, 'QCC_DUMP', 'QCC_MID_OFF', 'QCC_IR_STATS', 'QCC_DBG_MID', 'QCC_DBG_SDATA', 'QCC_DBG_RANGE'):
        e.pop(k, None)
    e['QCC_RT_PATH'] = RT
    return e


def parse_rng(txt):
    loops = [tuple(m.groups()) for m in RX_LOOP.finditer(txt)]
    loopni = [tuple(m.groups()) for m in RX_LOOPNI.finditer(txt)]
    rej = [tuple(m.groups()) for m in RX_LOOPREJ.finditer(txt)]
    rng = [tuple(m.groups()) for m in RX_RANGE.finditer(txt)]
    divc = [(m.group(1), int(m.group(2)), int(m.group(3))) for m in RX_DIVC.finditer(txt)]
    divv = [(m.group(1), m.group(2), int(m.group(3))) for m in RX_DIVV.finditer(txt)]
    return loops, loopni, rej, rng, divc, divv


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(REPO, 'qcc_zh_seed.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(REPO, a.cc)
    if not os.path.exists(cc):
        print('[SKIP] 缺编译器: %s' % cc)
        return 2
    w = tmp_dir('qcc_midrange')
    env = clean_env()
    bad = []

    def gcc_expect(srcpath, tag):
        g = os.path.join(w, 'gcc_%s.exe' % tag)
        gr = subprocess.run(['gcc', '-O0', '-w', srcpath, '-o', g], capture_output=True, timeout=120)
        if gr.returncode != 0:
            return None
        return (subprocess.run([g], capture_output=True, timeout=30).stdout or b'').decode('utf-8', 'replace').strip()

    def run_set(label, code):
        sp = os.path.join(w, 'in_%s.c' % label)
        open(sp, 'w', encoding='ascii', newline='\n').write(code)
        gout = gcc_expect(sp, label)
        if gout is None:
            bad.append('%s gcc 编译失败' % label)
            return '', ''
        for tag, flags in [('O0', ['-O0']), ('O1', ['-O1']), ('O2', ['-O2'])]:
            exe = os.path.join(w, 'in_%s_%s.exe' % (label, tag))
            rr = subprocess.run([cc] + flags + [sp, '-o', exe], capture_output=True, env=env, timeout=120)
            txt = ((rr.stdout or b'') + (rr.stderr or b'')).decode('utf-8', 'replace')
            if rr.returncode != 0 or not os.path.exists(exe):
                bad.append('%s/%s 编译 rc=%d %s' % (label, tag, rr.returncode, txt[-160:]))
                continue
            rt = subprocess.run([exe], capture_output=True, timeout=30)
            out = (rt.stdout or b'').decode('utf-8', 'replace').strip()
            if (rt.returncode, out) != (0, gout):
                bad.append('%s/%s 输出/rc != gcc: %r vs %r' % (label, tag, (rt.returncode, out), (0, gout)))
            if '[RNG]' in txt:
                bad.append('%s/%s 未设 QCC_DBG_RANGE 却出现 [RNG] 输出' % (label, tag))
        e = dict(env); e['QCC_DBG_RANGE'] = '1'
        exe = os.path.join(w, 'in_%s_dbg.exe' % label)
        rr = subprocess.run([cc, '-O2', sp, '-o', exe], capture_output=True, env=e, timeout=120)
        dtxt = ((rr.stdout or b'') + (rr.stderr or b'')).decode('utf-8', 'replace')
        if rr.returncode != 0 or not os.path.exists(exe):
            bad.append('%s/dbg 编译 rc=%d %s' % (label, rr.returncode, dtxt[-160:]))
            return dtxt, gout
        rt = subprocess.run([exe], capture_output=True, timeout=30)
        out = (rt.stdout or b'').decode('utf-8', 'replace').strip()
        if (rt.returncode, out) != (0, gout):
            bad.append('%s/dbg 输出/rc != gcc: %r vs %r' % (label, (rt.returncode, out), (0, gout)))
        return dtxt, gout

    tmain, _ = run_set('main', SRC_MAIN)
    tneg, _ = run_set('neg', SRC_NEG)
    L, LNI, REJ, RNG, DC, DV = parse_rng(tmain)
    L2, LNI2, REJ2, RNG2, DC2, DV2 = parse_rng(tneg)
    # 正例：loop 行
    def want_loop(fn, var, init, bound, lo, hi, trip):
        for (f, v, sg, ini, bo, l, h, tr, ex, nv) in L:
            if (f, v, int(ini), int(bo), int(l), int(h), int(tr)) == (fn, var, init, bound, lo, hi, trip) and ex == '1' and nv == '1':
                return True
        return False
    for (ini, bo, lo, hi, tr) in [(0, 10, 0, 9, 10), (2, 10, 2, 9, 8), (0, 0, 0, -1, 0), (0, 1, 0, 0, 1)]:
        if not want_loop('main', 'i', ini, bo, lo, hi, tr):
            bad.append('正例 loop 缺 (main,i,init=%d,bound=%d,lo=%d,hi=%d,trip=%d): got=%r' % (ini, bo, lo, hi, tr, L))
    if not want_loop('main', 'j', 1, 6, 1, 5, 5):
        bad.append('正例 loop 缺 (main,j,init=1,bound=6,lo=1,hi=5,trip=5): got=%r' % (L,))
    if not any(r[0] == 'main' and r[1] == 'x' and int(r[2]) == 3 and int(r[3]) == 12 for r in RNG):
        bad.append('正例 range 缺 (main,x,[3,12]): got=%r' % (RNG,))
    for (c, nz) in [(7, 1), (13, 1)]:
        if not any(d[0] == 'main' and d[1] == c and d[2] == nz for d in DC):
            bad.append('正例 divok 缺 (c=%d nonzero=%d): got=%r' % (c, nz, DC))
    if not any(d[0] == 'main' and d[1] == 'j' and d[2] == 1 for d in DV):
        bad.append('正例 divok 缺 (var=j nonzero=1 仿射分母 j+1): got=%r' % (DV,))
    if not any(d[0] == 'main' and d[1] == 'y' and d[2] == 0 for d in DV):
        bad.append('正例 divok 缺 (var=y nonzero=0 未知分母 保守不证): got=%r' % (DV,))
    # 负例
    for want in ('varbound', 'down', 'step'):
        if not any(r[0] == 'main' and r[1] == want for r in REJ2):
            bad.append('负例 looprej 缺 (main,%s): got=%r' % (want, REJ2))
    if any(l[8] == '1' and l[0] == 'main' for l in L2):
        bad.append('负例 不应有 exact=1 的 loop 接受: got=%r' % (L2,))
    if not any(d[0] == 'main' and d[1] == 'y' and d[2] == 0 for d in DV2):
        bad.append('负例 divok 缺 (var=y nonzero=0): got=%r' % (DV2,))
    print('[rng] main loops: %r' % (L,))
    print('[rng] main range: %r' % (RNG,))
    print('[rng] main divc/divv: %r %r' % ([d for d in DC if d[0] == 'main'], [d for d in DV if d[0] == 'main']))
    print('[rng] neg  loops: %r loopni: %r rej(main): %r' % (L2, LNI2, [r for r in REJ2 if r[0] == 'main']))
    if bad:
        print('== P2-A B-5 值域/区间分析 判据: FAIL ==')
        for b in bad:
            print('  - ' + b)
        return 1
    print('== P2-A B-5 值域/区间分析 判据: PASS ==')
    return 0


if __name__ == '__main__':
    sys.exit(main())
