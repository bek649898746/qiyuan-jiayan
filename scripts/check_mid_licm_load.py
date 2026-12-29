#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""check_mid_licm_load —— P2-A M4f 判据：循环不变量成员 load hoist（K6 LICM 扩展 · 位 8 licm；2026-12-29 · 虾米）。

口径（施工表 v2 · P2-A M4f）：
  * 形态：M4d 安全成员 load（态3 结构体值 s.f / 态4 指针基 p->f；4B 整型；基=本地非静态非 volatile 可见变量；无空检/捕获/免解/长标）。
  * 不变/别名证明（保守 fail-closed）：循环 经 中端提扫 通过（仅 局部标量写/纯整/值引用/安全成员 load；无成员/解引用/下标/静态写、无调用）→ 无任何 内存写；
    基槽 在 循环内 无写（中端提槽G 写G==0）；同键 在 循环内 出现 次数 == 1（重复 留给 M4d CSE）；volatile 拒（候选内 变量挥）。
  * trap 保守：态3（栈地址，不 trap）for/while 可 hoist；态4 指针基 仅 do-while（体必执行 >=1）才可 hoist —— for/while 0-trip 指针 load 不 投机（与 gcc -O2 同口径，gcc 也 不 在 0-trip 前 读）；
    do-while 路径 本切片未接入 中端提前（留 后续），故 首切片 实际 hoist 态3（for/while）+ 含成员 load 循环 中 值引用 load（安全，K6 原有能力）。
  * 含 成员 load 循环：中端提扫 通过（见载>0）但 禁 promo（防 基槽 被 提升 致 成员 load 读旧槽）与 K5 段扫（保 提同总=0 让 M4d/E 路径）；
    K6 先 找 成员 load hoist（中端提载找 登记 r10），无 则 中端提扫2 可 hoist 不变值引用/纯整（原 K6 能力）。
  * 与 M4d/E 共存：wrapper 在 提开!=0 但 提同总==0（r11 空）时 仍 消费 中端载同（排除 K6 hoist 节 本身）。
  * 开关：--no-mid-licm / QCC_MID_OFF=licm / --no-mid-all；QCC_DBG_MID：`[MID] licm 载 选 节=`（成员 load hoist 登记）/`[MID] licm hoist=1 跳=.. 根=`；
    [IR-STATS] mid licm 命中；未设 env 无 [MID] licm。
探针 SRC_MAIN：sv（for + 结构体值 s.a 单次）→ hoist；sv2（while + s.a/s.b 两 不同键）→ hoist 一 个；
  fw（for 指针 p->a）→ 不 hoist 成员（0-trip 保守）；rep（for 重复 p->a x2）→ 不 hoist；wr（循环写 p）→ 不 hoist；mw（循环 成员写）→ 整循环 拒；fw(&s,0) 0-trip 不崩。
  负例单文件：SRC_FW0（仅 fw + 0-trip）、SRC_REP、SRC_WR、SRC_VOL（volatile struct S *p for）→ 无 `[MID] licm 载 选`。
断言：
  1. O0/O1/O2/--no-mid-licm/QCC_MID_OFF=licm/--no-mid-all 输出+rc == gcc；
  2. -O2 != --no-mid-licm；--no-mid-licm == QCC_MID_OFF=licm；--no-mid-all == -O1；
  3. QCC_DBG_MID：-O2 有 `[MID] licm 载 选 节=` >= 1 且 `[MID] licm hoist=1` >= 1；[IR-STATS] mid licm 命中 >0；--no-mid-licm 无 `[MID] licm`；未设 env 无；
  4. 负例单文件 均 无 `[MID] licm 载 选` 且 输出 == gcc；fw(&s,0) 输出 0 不崩；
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
struct S { int a; int b; };
int sv(int n) {
    struct S s; int i, t = 0;
    s.a = 7; s.b = 3;
    for (i = 0; i < n; i++) { t += s.a; }
    return t;
}
int sv2(int n, int m) {
    struct S s; int t = 0;
    s.a = 2; s.b = 5;
    while (n > 0) { t += s.a + s.b; n--; }
    return t + m;
}
int fw(struct S *p, int n) {
    int i, s = 0;
    for (i = 0; i < n; i++) { s += p->a; }
    return s;
}
int rep(struct S *p, int n) {
    int i, s = 0;
    for (i = 0; i < n; i++) { s += p->a; s += p->a; }
    return s;
}
int wr(struct S *p, struct S *q, int n) {
    int i, s = 0;
    for (i = 0; i < n; i++) { s += p->a; p = q; }
    return s;
}
int mw(struct S *s, int n) {
    int i, t = 0;
    s->a = 1;
    for (i = 0; i < n; i++) { t += s->a; s->a = t; }
    return t;
}
int main(void) {
    struct S s, q; int r1, r2, r3, r4, r5, r6;
    s.a = 2; s.b = 1; q.a = 5; q.b = 1;
    r1 = sv(5); r2 = sv2(4, 0); r3 = fw(&s, 4); r4 = rep(&s, 3); r5 = wr(&s, &q, 2); r6 = mw(&s, 3);
    printf("%d %d %d %d %d %d\n", r1, r2, r3, r4, r5, r6);
    printf("%d\n", fw(&s, 0));
    return 0;
}
'''

SRC_FW0 = r'''#include <stdio.h>
struct S { int a; int b; };
int fw(struct S *p, int n) {
    int i, s = 0;
    for (i = 0; i < n; i++) { s += p->a; }
    return s;
}
int main(void) { struct S s; s.a = 2; s.b = 1; printf("%d %d\n", fw(&s, 4), fw(&s, 0)); return 0; }
'''

SRC_REP = r'''#include <stdio.h>
struct S { int a; int b; };
int rep(struct S *p, int n) {
    int i, s = 0;
    for (i = 0; i < n; i++) { s += p->a; s += p->a; }
    return s;
}
int main(void) { struct S s; s.a = 2; s.b = 1; printf("%d\n", rep(&s, 3)); return 0; }
'''

SRC_WR = r'''#include <stdio.h>
struct S { int a; int b; };
int wr(struct S *p, struct S *q, int n) {
    int i, s = 0;
    for (i = 0; i < n; i++) { s += p->a; p = q; }
    return s;
}
int main(void) { struct S s, q; s.a = 2; s.b = 1; q.a = 5; q.b = 1; printf("%d\n", wr(&s, &q, 2)); return 0; }
'''

SRC_VOL = r'''#include <stdio.h>
struct S { int a; int b; };
int vw(volatile struct S *p, int n) {
    int i, s = 0;
    for (i = 0; i < n; i++) { s += p->a; }
    return s;
}
int main(void) { struct S s; s.a = 2; s.b = 1; printf("%d\n", vw(&s, 4)); return 0; }
'''


def clean_env():
    e = dict(os.environ)
    for k in (_QCGEN, 'QCC_DUMP', 'QCC_MID_OFF', 'QCC_IR_STATS', 'QCC_DBG_MID', 'QCC_DBG_SDATA', 'QCC_DBG_RANGE', 'QCC_DBG_CSE', 'QCC_DBG_LM', 'QCC_DBG_LM2', 'QCC_DBG_LM3', 'QCC_DBG_LM4', 'QCC_DBG_LM5', 'QCC_DBG_LM6'):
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
    w = tmp_dir('qcc_midlicm')
    env = clean_env()
    bad = []

    def rd(p):
        return open(p, 'rb').read() if os.path.exists(p) else None

    def gcc_out(code, tag):
        sp = os.path.join(w, 'g_%s.c' % tag)
        open(sp, 'w', encoding='ascii', newline='\n').write(code)
        g = os.path.join(w, 'g_%s.exe' % tag)
        gr = subprocess.run(['gcc', '-O0', '-w', sp, '-o', g], capture_output=True, timeout=120)
        if gr.returncode != 0:
            return None
        return (subprocess.run([g], capture_output=True, timeout=30).stdout or b'').decode('utf-8', 'replace').strip().replace('\r', '')

    sp = os.path.join(w, 'in_main.c')
    open(sp, 'w', encoding='ascii', newline='\n').write(SRC_MAIN)
    gout = gcc_out(SRC_MAIN, 'main')
    if gout is None:
        print('gcc 失败'); return 1
    exes = {}
    for tag, flags in [('O0', ['-O0']), ('O1', ['-O1']), ('O2', ['-O2']), ('O2nol', ['-O2', '--no-mid-licm']),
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
        if '[MID] licm' in txt:
            bad.append('%s 未设 QCC_DBG_MID 却出现 [MID] licm' % tag)
    e = dict(env); e['QCC_MID_OFF'] = 'licm'
    exe = os.path.join(w, 'in_offenv.exe')
    rr = subprocess.run([cc, '-O2', sp, '-o', exe], capture_output=True, env=e, timeout=120)
    if rr.returncode == 0 and os.path.exists(exe):
        exes['offenv'] = exe
        rt = subprocess.run([exe], capture_output=True, timeout=30)
        out = (rt.stdout or b'').decode('utf-8', 'replace').strip().replace('\r', '')
        if (rt.returncode, out) != (0, gout):
            bad.append('offenv 输出/rc != gcc')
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
    rr2 = subprocess.run([cc, '-O2', '--no-mid-licm', sp, '-o', os.path.join(w, 'in_dbgno.exe')], capture_output=True, env=e2, timeout=120)
    ndtxt = ((rr2.stdout or b'') + (rr2.stderr or b'')).decode('utf-8', 'replace')
    if all(k in exes for k in ('O2', 'O2nol', 'O1', 'O2all', 'offenv')):
        if rd(exes['O2']) == rd(exes['O2nol']):
            bad.append('-O2 产物 == --no-mid-licm 产物')
        if rd(exes['O2nol']) != rd(exes['offenv']):
            bad.append('--no-mid-licm != QCC_MID_OFF=licm')
        if rd(exes['O2all']) != rd(exes['O1']):
            bad.append('--no-mid-all != -O1')
    else:
        bad.append('缺产物比较 exe: %r' % (sorted(exes.keys()),))
    nsel = len(re.findall(r'\[MID\]\s+licm\s+载\s+选\s+节=', dtxt))
    nhoist = len(re.findall(r'\[MID\]\s+licm\s+hoist=1', dtxt))
    if nsel < 1 or nhoist < 1:
        bad.append('-O2 licm 成员 load 命中不足 (载选=%d hoist=%d, 期望 >=1)' % (nsel, nhoist))
    m = re.search(r'\[IR-STATS\]\s+mid\s+.*?\blicm=(\d+)/(\d+)', dtxt)
    if not m:
        bad.append('[IR-STATS] mid 缺 licm= 字段')
    elif int(m.group(1)) <= 0:
        bad.append('[IR-STATS] mid licm 命中 = %s (期望 >0)' % m.group(1))
    if '[MID] licm' in ndtxt:
        bad.append('--no-mid-licm 下仍出现 [MID] licm 行')
    # 负例单文件
    for tag, code in [('fw0', SRC_FW0), ('rep', SRC_REP), ('wr', SRC_WR), ('vol', SRC_VOL)]:
        spn = os.path.join(w, 'in_%s.c' % tag)
        open(spn, 'w', encoding='ascii', newline='\n').write(code)
        gn = gcc_out(code, tag)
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
        if re.search(r'\[MID\]\s+licm\s+载\s+选\s+节=', tn):
            bad.append('%s 负例 仍出现 [MID] licm 载 选' % tag)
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
    print('[licml] 载选=%d hoist=%d stats=%s' % (nsel, nhoist, (m.group(0) if m else 'NONE')))
    if bad:
        print('== P2-A M4f 循环不变量成员 load hoist 判据: FAIL ==')
        for b in bad:
            print('  - ' + b)
        return 1
    print('== P2-A M4f 循环不变量成员 load hoist 判据: PASS ==')
    return 0


if __name__ == '__main__':
    sys.exit(main())
