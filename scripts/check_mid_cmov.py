#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""check_mid_cmov —— P2-A M4g 判据：if-conversion / cmov 试点（独立位 512 · --no-mid-cmov；2026-12-29 · 虾米）。

口径（施工表 v2 · P2-A M4g）：
  * 白名单 简单菱形：若 (条件) { v = A; } 否 { v = B; } —— 条件 无副作用 纯整（32 位 抽整比 或 纯整 expr）；
    A/B 纯整 32 位（无 调用 / 无 内存 load / 无 溢检 / 无 volatile / 非浮 / 非长）；目标 v 本函数 局部帧 4 字节 整型（值表存==1 宽==4）；
  * 发射：A→push; B→push; 条件→eax(0/1); neg→mask; pop B/A; 异或-与-异或 选择; 存 v（中发 堆庚 13）。无 分支跳转。
  * 保守 fail-closed：与 K5/K6（中端提开!=0）及 M4d/E r11 段（中端载同!=0）及 DCE 死赋值（中端覆&1）互斥；-O0/-O1 永不。
  * 开关：--no-mid-cmov / QCC_MID_OFF=cmov / --no-mid-all；QCC_DBG_MID：`[MID] cmov 跳=` + [IR-STATS] mid cmov=命中/拒；未设 env 无 [MID] cmov。
探针 SRC_MAIN：g（比较 > + 同目标 加减）、h2（非比 条件 s&1，bigbench 风格）、m（<= + 乘加/乘减）、x（while 循环内 条件——不保证命中，只验 == gcc）。
负例 单文件：CALL（条件 含调用）、DIFF（不同目标）、MULTI（then 多语句）、NOELSE、LONG（64 位）、VOL（volatile 全局读）、FLOATCOND（浮比较）、OVF（溢出检查 开）。
断言：
  1. O0/O1/O2/--no-mid-cmov/QCC_MID_OFF=cmov/--no-mid-all 输出+rc == gcc；
  2. -O2 != --no-mid-cmov；--no-mid-cmov == QCC_MID_OFF=cmov；--no-mid-all == -O1；
  3. QCC_DBG_MID：-O2 有 `[MID] cmov 跳=` >= 2 且 [IR-STATS] mid cmov 命中 >0；--no-mid-cmov 无 `[MID] cmov`；未设 env 无；
  4. 负例 均 无 `[MID] cmov 跳=` 且 输出 == gcc 且 O2 == no-cmov 产物；OVF 用 去 pragma gcc 金标准；
  5. -c：-O2 -c != -O1 -c；-O2 --no-mid-all -c == -O1 -c。
退出码: 0 = PASS / 1 = RED
"""
import argparse
import os
import re
import subprocess
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, 'scripts'))
from qcc_codegen import ENV_VAR as _QCGEN  # noqa: E402
from qcc_tmp import tmp_dir  # noqa: E402
RT = os.path.join(REPO, 'srclib', 'qcc_rt.c')

SRC_MAIN = r'''#include <stdio.h>
int g(int s) {
    if (s > 7341) s += 7777; else s -= 5555;
    return s;
}
int h2(int s) {
    if (s & 1) s += 7; else s -= 5;
    return s;
}
int m(int a, int b) {
    if (a <= b) a = a * 3 + 1; else a = b * 2 - 7;
    return a;
}
int x(int n) {
    int t = n, i;
    for (i = 0; i < 50; i++) { if (t > 100) t -= 37; else t += 11; }
    return t;
}
int main(void) {
    printf("%d %d %d %d\n", g(9421), g(1), g(7341), g(7342));
    printf("%d %d %d %d\n", h2(8), h2(7), h2(0), h2(-3));
    printf("%d %d %d\n", m(3, 5), m(9, 2), m(7, 7));
    printf("%d %d\n", x(90), x(300));
    return 0;
}
'''

SRC_NEG_CALL = r'''#include <stdio.h>
int f(int v) { return v + 1; }
int g(int s) { if (f(s) > 0) s += 7; else s -= 5; return s; }
int main(void) { printf("%d %d\n", g(3), g(-9)); return 0; }
'''

SRC_NEG_DIFF = r'''#include <stdio.h>
int g(int s) { int a = 0, b = 0; if (s > 0) a = 1; else b = 2; return a + b + s; }
int main(void) { printf("%d %d\n", g(3), g(-9)); return 0; }
'''

SRC_NEG_MULTI = r'''#include <stdio.h>
int g(int s) { if (s > 0) { s += 7; s += 1; } else { s -= 5; } return s; }
int main(void) { printf("%d %d\n", g(3), g(-9)); return 0; }
'''

SRC_NEG_NOELSE = r'''#include <stdio.h>
int g(int s) { if (s > 0) s += 7; return s; }
int main(void) { printf("%d %d\n", g(3), g(-9)); return 0; }
'''

SRC_NEG_LONG = r'''#include <stdio.h>
long g(long s) { if (s > 0) s += 7000000000L; else s -= 5000000000L; return s; }
int main(void) { printf("%ld %ld\n", g(3), g(-9)); return 0; }
'''

SRC_NEG_VOL = r'''#include <stdio.h>
volatile int vv;
int g(int s) { if (s > 0) s += vv; else s -= vv; return s; }
int main(void) { vv = 5; printf("%d %d\n", g(3), g(-9)); return 0; }
'''

SRC_NEG_FLOAT = r'''#include <stdio.h>
int g(double d, int a) { if (d > 1.5) a = 11; else a = 22; return a; }
int main(void) { printf("%d %d\n", g(2.0, 0), g(1.0, 0)); return 0; }
'''

SRC_NEG_OVF = r'''溢出检查 开;
#include <stdio.h>
int g(int s) { if (s > 0) s = s + 7; else s = s - 5; return s; }
int main(void) { printf("%d %d\n", g(3), g(-9)); return 0; }
'''


def clean_env():
    e = dict(os.environ)
    for k in list(e):
        if k in (_QCGEN,) or k.startswith('QCC_DBG') or k in ('QCC_DUMP', 'QCC_MID_OFF', 'QCC_IR_STATS'):
            e.pop(k, None)
    e['QCC_RT_PATH'] = RT
    return e


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(REPO, 'qcc_zh_seed.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(REPO, a.cc)
    if not os.path.exists(cc):
        print('[SKIP] 缺编译器: %s' % cc)
        return 2
    w = tmp_dir('qcc_midcmov')
    env = clean_env()
    bad = []

    def rd(p):
        return open(p, 'rb').read() if os.path.exists(p) else None

    def gcc_out(code, tag, strip_pragma=False):
        sp = os.path.join(w, 'g_%s.c' % tag)
        c2 = code
        if strip_pragma:
            c2 = '\n'.join(l for l in code.split('\n') if '溢出检查' not in l)
        open(sp, 'w', encoding='utf-8', newline='\n').write(c2)
        g = os.path.join(w, 'g_%s.exe' % tag)
        gr = subprocess.run(['gcc', '-O0', '-w', sp, '-o', g], capture_output=True, timeout=120)
        if gr.returncode != 0:
            return None
        return (subprocess.run([g], capture_output=True, timeout=30).stdout or b'').decode('utf-8', 'replace').strip().replace('\r', '')

    sp = os.path.join(w, 'in_main.c')
    open(sp, 'w', encoding='utf-8', newline='\n').write(SRC_MAIN)
    gout = gcc_out(SRC_MAIN, 'main')
    if gout is None:
        print('gcc 失败'); return 1
    exes = {}
    for tag, flags in [('O0', ['-O0']), ('O1', ['-O1']), ('O2', ['-O2']), ('O2noc', ['-O2', '--no-mid-cmov']),
                       ('O2all', ['-O2', '--no-mid-all'])]:
        exe = os.path.join(w, 'in_%s.exe' % tag)
        rr = subprocess.run([cc] + flags + [sp, '-o', exe], capture_output=True, env=env, timeout=120)
        txt = ((rr.stdout or b'') + (rr.stderr or b'')).decode('utf-8', 'replace')
        if rr.returncode != 0 or not os.path.exists(exe):
            bad.append('%s 编译 rc=%d %s' % (tag, rr.returncode, txt[-160:]))
            continue
        exes[tag] = exe
        rt = subprocess.run([exe], capture_output=True, timeout=30)
        out = (rt.stdout or b'').decode('utf-8', 'replace').strip().replace('\r', '')
        if (rt.returncode, out) != (0, gout):
            bad.append('%s 输出/rc != gcc: %r vs %r' % (tag, (rt.returncode, out), (0, gout)))
        if '[MID] cmov' in txt:
            bad.append('%s 未设 QCC_DBG_MID 却出现 [MID] cmov' % tag)
    e = dict(env); e['QCC_MID_OFF'] = 'cmov'
    exe = os.path.join(w, 'in_offenv.exe')
    rr = subprocess.run([cc, '-O2', sp, '-o', exe], capture_output=True, env=e, timeout=120)
    if rr.returncode == 0 and os.path.exists(exe):
        exes['offenv'] = exe
        rt = subprocess.run([exe], capture_output=True, timeout=30)
        out = (rt.stdout or b'').decode('utf-8', 'replace').strip().replace('\r', '')
        if (rt.returncode, out) != (0, gout):
            bad.append('offenv 输出/rc != gcc')
    else:
        bad.append('offenv 编译 rc=%d' % rr.returncode)
    e = dict(env); e['QCC_DBG_MID'] = '1'; e['QCC_IR_STATS'] = '1'
    exe = os.path.join(w, 'in_dbg.exe')
    rr = subprocess.run([cc, '-O2', sp, '-o', exe], capture_output=True, env=e, timeout=120)
    dtxt = ((rr.stdout or b'') + (rr.stderr or b'')).decode('utf-8', 'replace')
    if rr.returncode != 0 or not os.path.exists(exe):
        bad.append('dbg 编译 rc=%d %s' % (rr.returncode, dtxt[-160:]))
    else:
        rt = subprocess.run([exe], capture_output=True, timeout=30)
        out = (rt.stdout or b'').decode('utf-8', 'replace').strip().replace('\r', '')
        if (rt.returncode, out) != (0, gout):
            bad.append('dbg 输出/rc != gcc: %r' % ((rt.returncode, out),))
    e2 = dict(env); e2['QCC_DBG_MID'] = '1'
    rr2 = subprocess.run([cc, '-O2', '--no-mid-cmov', sp, '-o', os.path.join(w, 'in_dbgno.exe')], capture_output=True, env=e2, timeout=120)
    ndtxt = ((rr2.stdout or b'') + (rr2.stderr or b'')).decode('utf-8', 'replace')
    if all(k in exes for k in ('O2', 'O2noc', 'O1', 'O2all', 'offenv')):
        if rd(exes['O2']) == rd(exes['O2noc']):
            bad.append('-O2 产物 == --no-mid-cmov 产物')
        if rd(exes['O2noc']) != rd(exes['offenv']):
            bad.append('--no-mid-cmov != QCC_MID_OFF=cmov')
        if rd(exes['O2all']) != rd(exes['O1']):
            bad.append('--no-mid-all != -O1')
    else:
        bad.append('缺产物比较 exe: %r' % (sorted(exes.keys()),))
    ncm = len(re.findall(r'\[MID\]\s+cmov\s+跳=', dtxt))
    if ncm < 2:
        bad.append('-O2 cmov 命中不足 (跳=%d, 期望 >=2)' % ncm)
    m = re.search(r'\[IR-STATS\]\s+mid\s+.*?\bcmov=(\d+)/(\d+)', dtxt)
    if not m:
        bad.append('[IR-STATS] mid 缺 cmov= 字段')
    elif int(m.group(1)) <= 0:
        bad.append('[IR-STATS] mid cmov 命中 = %s (期望 >0)' % m.group(1))
    if '[MID] cmov' in ndtxt:
        bad.append('--no-mid-cmov 下仍出现 [MID] cmov 行')
    # 负例单文件
    for tag, code, strip in [('call', SRC_NEG_CALL, False), ('diff', SRC_NEG_DIFF, False), ('multi', SRC_NEG_MULTI, False),
                             ('noelse', SRC_NEG_NOELSE, False), ('long', SRC_NEG_LONG, False), ('vol', SRC_NEG_VOL, False),
                             ('float', SRC_NEG_FLOAT, False), ('ovf', SRC_NEG_OVF, True)]:
        spn = os.path.join(w, 'in_%s.c' % tag)
        open(spn, 'w', encoding='utf-8', newline='\n').write(code)
        gn = gcc_out(code, tag, strip)
        if gn is None:
            bad.append('%s gcc 失败' % tag); continue
        en = dict(env); en['QCC_DBG_MID'] = '1'
        exen = os.path.join(w, 'neg_%s.exe' % tag)
        rrn = subprocess.run([cc, '-O2', spn, '-o', exen], capture_output=True, env=en, timeout=120)
        tn = ((rrn.stdout or b'') + (rrn.stderr or b'')).decode('utf-8', 'replace')
        if rrn.returncode != 0 or not os.path.exists(exen):
            bad.append('%s 编译 rc=%d' % (tag, rrn.returncode)); continue
        rtn = subprocess.run([exen], capture_output=True, timeout=30)
        outn = (rtn.stdout or b'').decode('utf-8', 'replace').strip().replace('\r', '')
        if (rtn.returncode, outn) != (0, gn):
            bad.append('%s 输出/rc != gcc: %r vs %r' % (tag, (rtn.returncode, outn), (0, gn)))
        if re.search(r'\[MID\]\s+cmov\s+跳=', tn):
            bad.append('%s 负例 仍出现 [MID] cmov 跳' % tag)
        exen2 = os.path.join(w, 'neg2_%s.exe' % tag)
        rr2 = subprocess.run([cc, '-O2', '--no-mid-cmov', spn, '-o', exen2], capture_output=True, env=env, timeout=120)
        if rr2.returncode == 0 and os.path.exists(exen2) and rd(exen) != rd(exen2):
            bad.append('%s 负例 -O2 != --no-mid-cmov' % tag)
    # -c
    o2c = os.path.join(w, 'm_o2.o'); o1c = os.path.join(w, 'm_o1.o'); oac = os.path.join(w, 'm_all.o')
    r1 = subprocess.run([cc, '-c', '-O2', sp, '-o', o2c], capture_output=True, env=env, timeout=120)
    r2 = subprocess.run([cc, '-c', '-O1', sp, '-o', o1c], capture_output=True, env=env, timeout=120)
    r3 = subprocess.run([cc, '-c', '-O2', '--no-mid-all', sp, '-o', oac], capture_output=True, env=env, timeout=120)
    if r1.returncode == 0 and r2.returncode == 0 and r3.returncode == 0:
        if rd(o2c) == rd(o1c):
            bad.append('-O2 -c == -O1 -c（期望有差）')
        if rd(oac) != rd(o1c):
            bad.append('-O2 --no-mid-all -c != -O1 -c')
    else:
        bad.append('-c 编译失败 rc=%d/%d/%d' % (r1.returncode, r2.returncode, r3.returncode))
    print('[cmov] 跳=%d stats=%s' % (ncm, (m.group(0) if m else 'NONE')))
    if bad:
        print('== P2-A M4g if-conversion/cmov 试点 判据: FAIL ==')
        for b in bad:
            print('  - ' + b)
        return 1
    print('== P2-A M4g if-conversion/cmov 试点 判据: PASS ==')
    return 0


if __name__ == '__main__':
    sys.exit(main())
