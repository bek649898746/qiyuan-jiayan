#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""check_mid_cse_load —— P2-A M4d 判据：块内冗余成员 load CSE（位 2 cse；2026-12-29 · 虾米）。

口径（施工表 v2 · P2-A M4d 首切片）：
  * 形态：成员 load 态3（结构体值 s.f）/ 态4（指针基 p->f，取值形 0/1/2），4B 整型，本地帧标量基（非静态/非 volatile/无空检/无捕获/免解0/无长标/非位域外）。
  * 机制：每函数 终发相（中端载遍>=2，值表完整）预扫 L1 直线段（候选事件/局部标量写/屏障），段结 离线模拟 单 r11 驻留
    （Belady 式 换出）→ 标记 1=存首(r11) / 2=复发(取 r11)；发射期 IR发节点体 消费（仅 重放中 且 提开==0 且 提预开==0）。
  * 屏障（fail-closed）：成员/解引用/下标写(非局部标量写)、调用、控制流(条件跳/跳/标号/返回)、未知与复杂 load
    （下标 load / 表达式基 / 取址等）、溢出检查、下标索引 等 一律清驻留；局部标量写 仅失效 基槽==写槽 的驻留。
  * r11 互斥：中端提开!=0（循环提升 / K5 GVN / K6 LICM / K6 hoist 生效中）→ 本 pass 不消费（让位 K5/K6）。
  * 开关：--no-mid-cse / QCC_MID_OFF=cse / --no-mid-all；[IR-STATS] mid 行尾 cse=%d/%d；QCC_DBG_MID 输出 [MID] cse 存/取/预扫。
  * 首切片 不含 下标 load（arr[i] 索引求值 必用 r11，另立设计）；arr[i] 重复 断言 运行正确（不命中）。
探针：
  SRC_MAIN：循环内跨语句 p->a 重复（loop_cross）；同语句 p->a+p->a+p->a 3+ 重复（loop_same）；顺序多等价类 p->a/p->b（loop_multi）；
    写后不缓存 p->a=7（loop_store_after）；调用后不缓存 bump(p)（loop_call_after）；别名 *q += 1（loop_alias）；
    指针重绑定 p = q（loop_rep）；return 重复（ret_same）；if 条件重复（cond_same，可能共享节点 → 冲突撤销，仅求正确）；
    下标 load 重复 arr[i&7]（loop_idx，不缓存 仅求正确）；结构体值成员（loop_val）。
  SRC_VOL：volatile struct S *p 的 p->a 重复 → 不缓存（无 cse 命中 且 O2 == no-cse）。
  SRC_FLOAT：float/double 成员 → 非候选（无 cse 命中 且 O2 == no-cse）。
断言：
  1. -O0 / -O1 / -O2 / -O2 --no-mid-cse / -O2 QCC_MID_OFF=cse / -O2 --no-mid-all 运行输出/rc == gcc -O0；
  2. -O2 产物 != --no-mid-cse 产物（有命中）；--no-mid-cse 与 QCC_MID_OFF=cse 产物相等；--no-mid-all == -O1；
  3. QCC_DBG_MID=1：-O2 有 `[MID] cse 存` >=4 与 `[MID] cse 取` >=4；[IR-STATS] mid 有 `cse=` 且 cse 命中 > 0；
     -O1 / --no-mid-cse 无 `[MID] cse`；未设 env 无 `[MID] cse`；
  4. SRC_VOL / SRC_FLOAT：-O2 无 `[MID] cse 存/取`，且 -O2 产物 == --no-mid-cse 产物；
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
struct S { int a; int b; int c; };
int bump(struct S *p) { p->b += 100; return p->b; }
int loop_cross(struct S *p, int n) {
    int i, s = 0;
    for (i = 0; i < n; i++) { s += p->a; s += p->a; }
    return s;
}
int loop_same(struct S *p, int n) {
    int i, s = 0;
    for (i = 0; i < n; i++) { s += p->a + p->a + p->a; }
    return s;
}
int loop_multi(struct S *p, int n) {
    int i, s = 0;
    for (i = 0; i < n; i++) { s += p->a; s += p->a; s += p->b; s += p->b; }
    return s;
}
int loop_store_after(struct S *p, int n) {
    int i, s = 0;
    for (i = 0; i < n; i++) { s += p->a; p->a = 7; s += p->a; }
    return s;
}
int loop_call_after(struct S *p, int n) {
    int i, s = 0;
    for (i = 0; i < n; i++) { s += p->b; s += bump(p); s += p->b; }
    return s;
}
int loop_alias(struct S *p, int n) {
    int i, s = 0; int *q = &p->a;
    for (i = 0; i < n; i++) { s += p->a; *q += 1; }
    return s;
}
int loop_rep(struct S *p, struct S *q, int n) {
    int i, s = 0;
    for (i = 0; i < n; i++) { s += p->a; p = q; s += p->a; }
    return s;
}
int ret_same(struct S *p) { return p->a + p->a; }
int cond_same(struct S *p) { if (p->a == p->a) return 1; return 0; }
int loop_idx(struct S *p, int *a, int n) {
    int i, s = 0;
    for (i = 0; i < n; i++) { s += a[i & 7]; s += a[i & 7]; s += p->a; }
    return s;
}
int main(void) {
    struct S s, q; int arr[8]; int i;
    int r1, r2, r3, r4, r5, r6, r7, r8, r9, r10;
    s.a = 3; s.b = 5; s.c = 9; q.a = 11; q.b = 13; q.c = 17;
    for (i = 0; i < 8; i++) arr[i] = i + 1;
    r1 = loop_cross(&s, 6);
    r2 = loop_same(&s, 6);
    r3 = loop_multi(&s, 5);
    r4 = loop_store_after(&s, 4);
    r5 = loop_call_after(&s, 3);
    r6 = loop_alias(&s, 4);
    r7 = loop_rep(&s, &q, 3);
    r8 = ret_same(&s);
    r9 = cond_same(&s);
    r10 = loop_idx(&s, arr, 9);
    printf("%d %d %d %d %d %d %d %d %d %d\n", r1, r2, r3, r4, r5, r6, r7, r8, r9, r10);
    printf("%d %d %d\n", s.a, s.b, q.a);
    return 0;
}
'''

SRC_VOL = r'''#include <stdio.h>
struct S { int a; int b; };
int vloop(volatile struct S *p, int n) {
    int i, s = 0;
    for (i = 0; i < n; i++) { s += p->a; s += p->a; }
    return s;
}
int main(void) { struct S s; s.a = 5; s.b = 6; printf("%d\n", vloop(&s, 4)); return 0; }
'''

SRC_FLOAT = r'''#include <stdio.h>
struct F { float f; double g; int k; };
int floop(struct F *p, int n) {
    int i; double s = 0;
    for (i = 0; i < n; i++) { s += p->f; s += p->g; s += p->f; }
    return (int)s;
}
int main(void) { struct F f; f.f = 1.5f; f.g = 2.25; f.k = 7; printf("%d\n", floop(&f, 4)); return 0; }
'''


def clean_env():
    e = dict(os.environ)
    for k in (_QCGEN, 'QCC_DUMP', 'QCC_MID_OFF', 'QCC_IR_STATS', 'QCC_DBG_MID', 'QCC_DBG_SDATA', 'QCC_DBG_RANGE', 'QCC_DBG_CSE'):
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
    w = tmp_dir('qcc_midcse')
    env = clean_env()
    bad = []

    def gcc_expect(srcpath, tag):
        g = os.path.join(w, 'gcc_%s.exe' % tag)
        gr = subprocess.run(['gcc', '-O0', '-w', srcpath, '-o', g], capture_output=True, timeout=120)
        if gr.returncode != 0:
            return None
        return (subprocess.run([g], capture_output=True, timeout=30).stdout or b'').decode('utf-8', 'replace').strip().replace('\r', '')

    def run_set(label, code):
        sp = os.path.join(w, 'in_%s.c' % label)
        open(sp, 'w', encoding='ascii', newline='\n').write(code)
        gout = gcc_expect(sp, label)
        if gout is None:
            bad.append('%s gcc 编译失败' % label)
            return {}
        exes = {}
        for tag, flags in [('O0', ['-O0']), ('O1', ['-O1']), ('O2', ['-O2']), ('O2nocse', ['-O2', '--no-mid-cse']),
                           ('O2all', ['-O2', '--no-mid-all'])]:
            exe = os.path.join(w, 'in_%s_%s.exe' % (label, tag))
            rr = subprocess.run([cc] + flags + [sp, '-o', exe], capture_output=True, env=env, timeout=120)
            txt = ((rr.stdout or b'') + (rr.stderr or b'')).decode('utf-8', 'replace')
            if rr.returncode != 0 or not os.path.exists(exe):
                bad.append('%s/%s 编译 rc=%d %s' % (label, tag, rr.returncode, txt[-160:]))
                continue
            exes[tag] = exe
            rt = subprocess.run([exe], capture_output=True, timeout=30)
            out = (rt.stdout or b'').decode('utf-8', 'replace').strip().replace('\r', '')
            if (rt.returncode, out) != (0, gout):
                bad.append('%s/%s 输出/rc != gcc: %r vs %r' % (label, tag, (rt.returncode, out), (0, gout)))
            if '[MID] cse' in txt:
                bad.append('%s/%s 未设 QCC_DBG_MID 却出现 [MID] cse 输出' % (label, tag))
        # QCC_MID_OFF=cse
        e = dict(env); e['QCC_MID_OFF'] = 'cse'
        exe = os.path.join(w, 'in_%s_offenv.exe' % label)
        rr = subprocess.run([cc, '-O2', sp, '-o', exe], capture_output=True, env=e, timeout=120)
        if rr.returncode == 0 and os.path.exists(exe):
            exes['offenv'] = exe
            rt = subprocess.run([exe], capture_output=True, timeout=30)
            out = (rt.stdout or b'').decode('utf-8', 'replace').strip().replace('\r', '')
            if (rt.returncode, out) != (0, gout):
                bad.append('%s/offenv 输出/rc != gcc' % label)
        # DBG
        e = dict(env); e['QCC_DBG_MID'] = '1'; e['QCC_IR_STATS'] = '1'
        exe = os.path.join(w, 'in_%s_dbg.exe' % label)
        rr = subprocess.run([cc, '-O2', sp, '-o', exe], capture_output=True, env=e, timeout=120)
        dtxt = ((rr.stdout or b'') + (rr.stderr or b'')).decode('utf-8', 'replace')
        if rr.returncode != 0 or not os.path.exists(exe):
            bad.append('%s/dbg 编译 rc=%d %s' % (label, rr.returncode, dtxt[-160:]))
        else:
            rt = subprocess.run([exe], capture_output=True, timeout=30)
            out = (rt.stdout or b'').decode('utf-8', 'replace').strip().replace('\r', '')
            if (rt.returncode, out) != (0, gout):
                bad.append('%s/dbg 输出/rc != gcc: %r' % (label, (rt.returncode, out)))
        # -O2 --no-mid-cse DBG (期望 0 cse)
        e2 = dict(env); e2['QCC_DBG_MID'] = '1'
        exe2 = os.path.join(w, 'in_%s_dbgno.exe' % label)
        rr2 = subprocess.run([cc, '-O2', '--no-mid-cse', sp, '-o', exe2], capture_output=True, env=e2, timeout=120)
        ndtxt = ((rr2.stdout or b'') + (rr2.stderr or b'')).decode('utf-8', 'replace')
        return {'exes': exes, 'dbg': dtxt, 'dbgno': ndtxt, 'gout': gout}

    def rd(p):
        if not os.path.exists(p):
            return None
        return open(p, 'rb').read()

    rmain = run_set('main', SRC_MAIN)
    rvol = run_set('vol', SRC_VOL)
    rflt = run_set('flt', SRC_FLOAT)
    ex = rmain.get('exes', {})
    # 2) 产物差
    if all(k in ex for k in ('O2', 'O2nocse', 'O1', 'O2all', 'offenv')):
        if rd(ex['O2']) == rd(ex['O2nocse']):
            bad.append('main: -O2 产物 == --no-mid-cse 产物（无命中/无改写）')
        if rd(ex['O2nocse']) != rd(ex['offenv']):
            bad.append('main: --no-mid-cse != QCC_MID_OFF=cse')
        if rd(ex['O2all']) != rd(ex['O1']):
            bad.append('main: --no-mid-all != -O1')
    else:
        bad.append('main: 缺产物比较所需 exe: %r' % (sorted(ex.keys()),))
    # 3) 命中行
    d = rmain.get('dbg', '')
    nstore = len(re.findall(r'\[MID\]\s+cse\s+存\s+节=', d))
    nget = len(re.findall(r'\[MID\]\s+cse\s+取\s+节=', d))
    if nstore < 4 or nget < 4:
        bad.append('main: -O2 cse 命中不足 (存=%d 取=%d, 期望 各>=4)' % (nstore, nget))
    m = re.search(r'\[IR-STATS\]\s+mid\s+.*?\bcse=(\d+)/(\d+)', d)
    if not m:
        bad.append('main: [IR-STATS] mid 缺 cse=%d/%d 字段')
    elif int(m.group(1)) <= 0:
        bad.append('main: [IR-STATS] mid cse 命中 = %s (期望 >0)' % m.group(1))
    if '[MID] cse' in rmain.get('dbgno', ''):
        bad.append('main: --no-mid-cse 下仍出现 [MID] cse 行')
    # 4) volatile / float 不命中
    for lab, rr in [('vol', rvol), ('flt', rflt)]:
        ddbg = rr.get('dbg', '')
        if re.search(r'\[MID\]\s+cse\s+(存|取)\s+节=', ddbg):
            bad.append('%s: 负例仍出现 cse 存/取 命中' % lab)
        e2 = rr.get('exes', {})
        if all(k in e2 for k in ('O2', 'O2nocse')):
            if rd(e2['O2']) != rd(e2['O2nocse']):
                bad.append('%s: 负例 -O2 != --no-mid-cse（应不缓存）' % lab)
    # 5) -c
    sp = os.path.join(w, 'in_main.c')
    o2c = os.path.join(w, 'main_o2.o'); o1c = os.path.join(w, 'main_o1.o'); oac = os.path.join(w, 'main_all.o')
    r1 = subprocess.run([cc, '-c', '-O2', sp, '-o', o2c], capture_output=True, env=env, timeout=120)
    r2 = subprocess.run([cc, '-c', '-O1', sp, '-o', o1c], capture_output=True, env=env, timeout=120)
    r3 = subprocess.run([cc, '-c', '-O2', '--no-mid-all', sp, '-o', oac], capture_output=True, env=env, timeout=120)
    if r1.returncode == 0 and r2.returncode == 0 and r3.returncode == 0:
        if rd(o2c) == rd(o1c):
            bad.append('main: -O2 -c == -O1 -c（期望有差）')
        if rd(oac) != rd(o1c):
            bad.append('main: -O2 --no-mid-all -c != -O1 -c')
    else:
        bad.append('main: -c 编译失败 rc=%d/%d/%d' % (r1.returncode, r2.returncode, r3.returncode))
    print('[cse] main: 存=%d 取=%d  stats=%s' % (nstore, nget, (m.group(0) if m else 'NONE')))
    if bad:
        print('== P2-A M4d 块内冗余成员 load CSE 判据: FAIL ==')
        for b in bad:
            print('  - ' + b)
        return 1
    print('== P2-A M4d 块内冗余成员 load CSE 判据: PASS ==')
    return 0


if __name__ == '__main__':
    sys.exit(main())
