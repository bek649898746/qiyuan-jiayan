#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""check_mid_aa —— P2-B M7 判据：AA / 逃逸 首切片 + restrict 语义 落地（位 4096 aa；2026-12-29 · 虾米）。

口径（施工表 v2 · P2-B M7 首切片）：
  * 对象模型（函数内, 流不敏感, fail-closed）:
      A 对象（>0 = 变量序+1）: 非逃逸 局部 结构体值 变量（非数组/非指针/非静态/非volatile/未取址 逃标==0）
      R 组（<0 = -(变量序+1)）: restrict 形参 指针（三键: 变量序+名+函数序；取址/溢出 → 不认）
      0 = 未知（逃逸/全局/参数/数组/未知指针）
  * 写事件 序4（对象写）: 仅 存态9（局部结构体值成员写 s.f=）/ 存态10（指针基写 p->f= 且基是 restrict 形参）；
    其余写 / 调用 / 控制流 保持 序2 屏障（r11 跨块/跨调用 不可信）。
  * 击落规则（中端载对象击）: 候选 未知 → 击落；对象码 == 写对象码 → 击落；否 → 保留
    （非逃逸 A 对象 只 可能被 同对象 写改；不同 A 对象 不别名；restrict R 组 互不别名；A 与 R 不别名）。
  * 开关: --no-mid-aa / QCC_MID_OFF=aa / --no-mid-all；[IR-STATS] mid 行尾 aa=%d/%d；QCC_DBG_MID 输出 [MID] aa 候选/写。
探针：
  SRC_MAIN（正例）:
    diff_obj     : 不同 非逃逸 局部 结构体s/t —— t.a=9 写 不击落 s.a 驻留（s.a 两次读取 → CSE 取）
    restrict_pair: p/q 两个 restrict 形参 —— q->a=77 写 不击落 p->a 驻留
    restrict_val : 非逃逸 局部 s.a 与 restrict p->a 写 不别名
  SRC_NEG（负例,fail-closed）:
    neg_alias_pair: 普通 p/q 形参 —— q->a 写 是 屏障，p->a 不得 跨写 缓存
    neg_escaped   : 局部 s 取址逃逸（p=&s）—— p->a 写 不得 缓存 s.a
    neg_arr       : 数组 a[0]/a[1] 写后读 —— 数组 非 A 对象，不得 缓存
    neg_vol       : volatile 成员 —— 不得 缓存
断言:
  1. 各档 -O0/-O1/-O2/--no-mid-aa/--no-mid-all/QCC_MID_OFF=aa 运行 == gcc -O0；
  2. -O2 产物 != --no-mid-aa 产物；--no-mid-aa == QCC_MID_OFF=aa；--no-mid-all == -O1；
  3. SRC_MAIN DBG+STATS: [MID] aa 候选 >= 2、[MID] aa 写 >= 2；[IR-STATS] mid 含 aa=hit/rej 且 hit>0；
     --no-mid-aa 下 无 [MID] aa 行 且 aa 命中 == 0；
  4. SRC_NEG: 无 [MID] aa 候选/写 行；-O2 产物 == --no-mid-aa 产物；运行 == gcc；
  5. -c: -O2 -c != -O1 -c；--no-mid-all -c == -O1 -c。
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

int diff_obj(int n) {
    struct S s, t;
    int i, r;
    s.a = 5; s.b = 0; s.c = 0;
    t.a = 1; t.b = 0; t.c = 0;
    r = 0;
    for (i = 0; i < n; i++) { r += s.a; t.a = 9; r += s.a; }
    return r + s.a + t.a;
}
int restrict_pair(struct S *restrict p, struct S *restrict q, int n) {
    int i, r;
    r = 0;
    for (i = 0; i < n; i++) { r += p->a; q->a = 77; r += p->a; }
    return r + p->a + q->a;
}
int restrict_val(struct S *restrict p, int n) {
    struct S s;
    int i, r;
    s.a = 3; s.b = 0; s.c = 0;
    r = 0;
    for (i = 0; i < n; i++) { r += s.a; p->a = 44; r += s.a; }
    return r + s.a + p->a;
}
int main(void) {
    struct S s, t;
    int r1, r2, r3;
    s.a = 5; s.b = 6; s.c = 7;
    t.a = 8; t.b = 9; t.c = 10;
    r1 = diff_obj(4);
    r2 = restrict_pair(&s, &t, 3);
    r3 = restrict_val(&t, 5);
    printf("AA %d %d %d\n", r1, r2, r3);
    printf("ST %d %d %d %d\n", s.a, t.a, s.b, s.c);
    return 0;
}
'''

SRC_NEG = r'''#include <stdio.h>
struct S { int a; int b; int c; };
int neg_alias_pair(struct S *p, struct S *q, int n) {
    int i, r;
    r = 0;
    for (i = 0; i < n; i++) { r += p->a; q->a = 77; r += p->a; }
    return r;
}
int neg_escaped(int n) {
    struct S s, t;
    struct S *p = &s;
    int i, r;
    s.a = 3; s.b = 0; s.c = 0;
    t.a = 1; t.b = 0; t.c = 0;
    r = 0;
    for (i = 0; i < n; i++) { r += s.a; t.a = 9; r += s.a; }
    return r + p->a;
}
int neg_arr(int n) {
    int a[4];
    int i, r;
    a[0] = 1; a[1] = 2; a[2] = 3; a[3] = 4;
    r = 0;
    for (i = 0; i < n; i++) { r += a[0]; a[1] = 9; r += a[0]; }
    return r + a[1];
}
int neg_vol(volatile struct S *p, int n) {
    int i, r;
    r = 0;
    for (i = 0; i < n; i++) { r += p->a; r += p->a; }
    return r;
}
int main(void) {
    struct S s, t;
    int r1, r2, r3, r4;
    s.a = 5; s.b = 6; s.c = 7;
    t.a = 8; t.b = 9; t.c = 10;
    r1 = neg_alias_pair(&s, &t, 3);
    r2 = neg_escaped(4);
    r3 = neg_arr(5);
    r4 = neg_vol(&s, 3);
    printf("NEG %d %d %d %d\n", r1, r2, r3, r4);
    return 0;
}
'''


def clean_env():
    e = dict(os.environ)
    for k in (_QCGEN, 'QCC_DUMP', 'QCC_MID_OFF', 'QCC_IR_STATS', 'QCC_DBG_MID'):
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
    w = tmp_dir('qcc_midaa')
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
        for tag, flags in [('O0', ['-O0']), ('O1', ['-O1']), ('O2', ['-O2']), ('O2noaa', ['-O2', '--no-mid-aa']),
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
            if '[MID] aa' in txt:
                bad.append('%s/%s 未设 QCC_DBG_MID 却出现 [MID] aa 输出' % (label, tag))
        # QCC_MID_OFF=aa
        e = dict(env); e['QCC_MID_OFF'] = 'aa'
        exe = os.path.join(w, 'in_%s_offenv.exe' % label)
        rr = subprocess.run([cc, '-O2', sp, '-o', exe], capture_output=True, env=e, timeout=120)
        if rr.returncode == 0 and os.path.exists(exe):
            exes['offenv'] = exe
            rt = subprocess.run([exe], capture_output=True, timeout=30)
            out = (rt.stdout or b'').decode('utf-8', 'replace').strip().replace('\r', '')
            if (rt.returncode, out) != (0, gout):
                bad.append('%s/offenv 输出/rc != gcc' % label)
        # DBG + STATS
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
        # --no-mid-aa DBG
        e2 = dict(env); e2['QCC_DBG_MID'] = '1'; e2['QCC_IR_STATS'] = '1'
        exe2 = os.path.join(w, 'in_%s_dbgno.exe' % label)
        rr2 = subprocess.run([cc, '-O2', '--no-mid-aa', sp, '-o', exe2], capture_output=True, env=e2, timeout=120)
        ndtxt = ((rr2.stdout or b'') + (rr2.stderr or b'')).decode('utf-8', 'replace')
        return {'exes': exes, 'dbg': dtxt, 'dbgno': ndtxt, 'gout': gout}

    def rd(p):
        if not os.path.exists(p):
            return None
        return open(p, 'rb').read()

    rmain = run_set('main', SRC_MAIN)
    rneg = run_set('neg', SRC_NEG)
    ex = rmain.get('exes', {})
    # 2) 产物差
    if all(k in ex for k in ('O2', 'O2noaa', 'O1', 'O2all', 'offenv')):
        if rd(ex['O2']) == rd(ex['O2noaa']):
            bad.append('main: -O2 产物 == --no-mid-aa 产物（无命中/无改写）')
        if rd(ex['O2noaa']) != rd(ex['offenv']):
            bad.append('main: --no-mid-aa != QCC_MID_OFF=aa')
        if rd(ex['O2all']) != rd(ex['O1']):
            bad.append('main: --no-mid-all != -O1')
    else:
        bad.append('main: 缺产物比较所需 exe: %r' % (sorted(ex.keys()),))
    # 3) 命中行
    d = rmain.get('dbg', '')
    ncand = len(re.findall(r'\[MID\]\s+aa\s+候选\s+节=', d))
    nstore = len(re.findall(r'\[MID\]\s+aa\s+写\s+节=', d))
    if ncand < 2 or nstore < 2:
        bad.append('main: -O2 aa 对象命中不足 (候选=%d 写=%d, 期望 各>=2)' % (ncand, nstore))
    m = re.search(r'\[IR-STATS\]\s+mid\s+.*?\baa=(\d+)/(\d+)', d)
    if not m:
        bad.append('main: [IR-STATS] mid 缺 aa=%d/%d 字段')
    elif int(m.group(1)) <= 0:
        bad.append('main: [IR-STATS] mid aa 命中 = %s (期望 >0)' % m.group(1))
    nget = len(re.findall(r'\[MID\]\s+cse\s+取\s+节=', d))
    if nget < 1:
        bad.append('main: -O2 cse 取 命中不足 (取=%d, 期望 >=1; AA 精化后应有 CSE 命中)' % nget)
    nd = rmain.get('dbgno', '')
    if re.search(r'\[MID\]\s+aa\s+', nd):
        bad.append('main: --no-mid-aa 下仍出现 [MID] aa 行')
    m2 = re.search(r'\[IR-STATS\]\s+mid\s+.*?\baa=(\d+)/(\d+)', nd)
    if m2 and int(m2.group(1)) != 0:
        bad.append('main: --no-mid-aa 下 aa 命中 = %s (期望 0)' % m2.group(1))
    # 4) 负例
    dn = rneg.get('dbg', '')
    if re.search(r'\[MID\]\s+aa\s+候选\s+节=', dn):
        bad.append('neg: 负例仍出现 aa 候选 命中')
    mn = re.search(r'\[IR-STATS\]\s+mid\s+.*?\baa=(\d+)/(\d+)', dn)
    if mn and int(mn.group(1)) != 0:
        bad.append('neg: 负例 aa 命中 = %s (期望 0)' % mn.group(1))
    if re.search(r'\[MID\]\s+cse\s+(存|取)\s+节=', dn):
        bad.append('neg: 负例出现 cse 存/取 命中')
    en = rneg.get('exes', {})
    if all(k in en for k in ('O2', 'O2noaa')):
        if rd(en['O2']) != rd(en['O2noaa']):
            bad.append('neg: 负例 -O2 != --no-mid-aa（应不缓存）')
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
            bad.append('main: --no-mid-all -c != -O1 -c')
    else:
        bad.append('main: -c 编译失败 rc=%d/%d/%d' % (r1.returncode, r2.returncode, r3.returncode))

    if bad:
        print('FAIL check_mid_aa (%d 项):' % len(bad))
        for b in bad:
            print('  -', b)
        return 1
    print('PASS check_mid_aa (候选=%d 写=%d aa=%s/%s)' % (ncand, nstore, m.group(1) if m else '-', m.group(2) if m else '-'))
    return 0


if __name__ == '__main__':
    sys.exit(main())
