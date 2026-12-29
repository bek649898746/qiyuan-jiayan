#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""check_mid_sdata —— P2-A B-6 判据：静态数据段只读解析（file-static 初始化表事实 + 只读/不逃逸 immutable 证明）（2026-12-29 · 虾米）。

口径（施工表 v2 · P2-A B-6）：
  * 解析完成后 `静读建表()` 扫描 文件级 static 数组的初始化表（1D、元素宽 1/2/4/8、元素数 <= 16）：
    元素值分类 = z(零/未列) · k:整数常量(帧汇 常量折叠) · fn:函数符号 · v:数据数组符号 · s:字符串字面量序 · &数据符号(取址)。
  * immutable 证明（全部满足才暴露，否则 fail-closed 拒绝）：
    file-static(逆酉) · 非 volatile/atomic · 非结构体数组 · 1D(域行数[1]==0) · 无坏初始化 ·
    全 TU 引用扫描（函数体 + 全局初始化器）无写（赋值/复合赋/自增/左值下标）且无逃逸（&T / 裸数组名退化传参或存指针）。
  * 暴露：`QCC_DBG_SDATA=1` 输出 `[SDATA] imm name=<n> n=<N> w=<W> e=<e0>,<e1>,...`；
    拒绝行 `[SDATA] rej name=<n> reason=init|noinit|write|escape`；未设 env 时零输出、不改任何发射。
探针（gcc -O0 金标准）：
  · 正例 main：static fn_t ptab[4]={op0..op3} -> fn:op0,fn:op1,fn:op2,fn:op3；
    static const int ktab[4]={10,20,30,40} -> k:10,k:20,k:30,k:40；static int zt[4]={1} -> k:1,z,z,z；
    断言各档输出+rc==gcc、imm 行齐全、元素串一致、未设 env 无 [SDATA]。
  · 负例 neg：wt(被写 wt[1]=20)/et(取址逃逸 ep=et)/extl(非 static)/pt(传参 sum2(pt))/vt(可变初始化 {1,x0})/
    vol(volatile)/it(it[0]++ 自增写)/iw(指针间接写 iwp=iw; iwp[0]=5) —— 全部不得出现 imm 行；
    可诊断 rej 行须各有其一（write/escape/init/noinit）。
    （extl 非 file-static 不入候选——无 imm/rej 均可，但必须不在 imm。）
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
typedef int (*fn_t)(int);
static int op0(int x) { return x + 3; }
static int op1(int x) { return x * 5 + 1; }
static int op2(int x) { return (x ^ 17) - 2; }
static int op3(int x) { return x - 7; }
static fn_t ptab[4] = { op0, op1, op2, op3 };
static const int ktab[4] = { 10, 20, 30, 40 };
static int zt[4] = { 1 };
int main(void) {
    int i, s = 0;
    for (i = 0; i < 16; i++) {
        s += ptab[i & 3](i) + ktab[i & 3] + zt[i & 3];
        s = (s * 3) & 0x7fffffff;
    }
    printf("%d\n", s);
    return 0;
}
'''

SRC_NEG = r'''#include <stdio.h>
static int op0(int x) { return x + 3; }
static int wt[4] = { 1, 2, 3, 4 };
static int et[2] = { 7, 8 };
static int *ep;
int extl[4] = { 1, 2, 3, 4 };
static int pt[2] = { 5, 6 };
static int sum2(int *p) { return p[0] + p[1]; }
static int vt[2] = { 1, 2 ? 5 : 7 };   /* ternary const expr: frame-fold rejects -> impure init (gcc ok) */
static volatile int vol[2] = { 1, 2 };
static int it[2] = { 9, 10 };
static int iw[2] = { 11, 12 };
static int *iwp;
int main(void) {
    int i, s = 0;
    wt[1] = 20;
    ep = et;
    s += sum2(pt);
    it[0]++;
    iwp = iw;
    iwp[0] = 5;
    for (i = 0; i < 8; i++)
        s += op0(i) + wt[i & 3] + et[i & 1] + extl[i & 3] + vol[i & 1] + it[i & 1] + iw[i & 1];
    printf("%d %d\n", s, vt[1]);
    return 0;
}
'''


def clean_env():
    e = dict(os.environ)
    for k in (_QCGEN, 'QCC_DUMP', 'QCC_MID_OFF', 'QCC_IR_STATS', 'QCC_DBG_MID', 'QCC_DBG_SDATA'):
        e.pop(k, None)
    e['QCC_RT_PATH'] = RT
    return e


SDATA_IMM = re.compile(r'\[SDATA\]\s+imm\s+name=(\S+)\s+n=(\d+)\s+w=(\d+)\s+e=(\S*)')
SDATA_REJ = re.compile(r'\[SDATA\]\s+rej\s+name=(\S+)\s+reason=(\S+)')


def parse_sdata(txt):
    imm = {}
    rej = {}
    for l in txt.splitlines():
        m = SDATA_IMM.search(l)
        if m:
            imm[m.group(1)] = (int(m.group(2)), int(m.group(3)), m.group(4))
            continue
        m = SDATA_REJ.search(l)
        if m:
            rej[m.group(1)] = m.group(2)
    return imm, rej


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(REPO, 'qcc_zh_seed.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(REPO, a.cc)
    if not os.path.exists(cc):
        print('[SKIP] 缺编译器: %s' % cc)
        return 2
    w = tmp_dir('qcc_midsdata')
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
            return {}, ''
        rows = {}
        dbg_txt = ''
        for tag, flags in [('O0', ['-O0']), ('O1', ['-O1']), ('O2', ['-O2'])]:
            exe = os.path.join(w, 'in_%s_%s.exe' % (label, tag))
            rr = subprocess.run([cc] + flags + [sp, '-o', exe], capture_output=True, env=env, timeout=120)
            txt = ((rr.stdout or b'') + (rr.stderr or b'')).decode('utf-8', 'replace')
            if rr.returncode != 0 or not os.path.exists(exe):
                bad.append('%s/%s 编译 rc=%d %s' % (label, tag, rr.returncode, txt[-160:]))
                continue
            rt = subprocess.run([exe], capture_output=True, timeout=30)
            out = (rt.stdout or b'').decode('utf-8', 'replace').strip()
            rows[tag] = (rt.returncode, out)
            if (rt.returncode, out) != (0, gout):
                bad.append('%s/%s 输出/rc != gcc: %r vs %r' % (label, tag, (rt.returncode, out), (0, gout)))
            if '[SDATA]' in txt:
                bad.append('%s/%s 未设 QCC_DBG_SDATA 却出现 [SDATA] 输出' % (label, tag))
        # 调试行：QCC_DBG_SDATA=1（-O2）
        e = dict(env); e['QCC_DBG_SDATA'] = '1'
        exe = os.path.join(w, 'in_%s_dbg.exe' % label)
        rr = subprocess.run([cc, '-O2', sp, '-o', exe], capture_output=True, env=e, timeout=120)
        dtxt = ((rr.stdout or b'') + (rr.stderr or b'')).decode('utf-8', 'replace')
        if rr.returncode != 0 or not os.path.exists(exe):
            bad.append('%s/dbg 编译 rc=%d %s' % (label, rr.returncode, dtxt[-160:]))
        else:
            rt = subprocess.run([exe], capture_output=True, timeout=30)
            out = (rt.stdout or b'').decode('utf-8', 'replace').strip()
            if (rt.returncode, out) != (0, gout):
                bad.append('%s/dbg 输出/rc != gcc: %r vs %r' % (label, (rt.returncode, out), (0, gout)))
            dbg_txt = dtxt
        return rows, dbg_txt

    rm, tmain = run_set('main', SRC_MAIN)
    rn, tneg = run_set('neg', SRC_NEG)
    imm_m, rej_m = parse_sdata(tmain)
    imm_n, rej_n = parse_sdata(tneg)

    # 正例断言
    for nm, (n, wd, e) in [('ptab', (4, 8, 'fn:op0,fn:op1,fn:op2,fn:op3')),
                           ('ktab', (4, 4, 'k:10,k:20,k:30,k:40')),
                           ('zt', (4, 4, 'k:1,z,z,z'))]:
        if nm not in imm_m:
            bad.append('正例 %s 未暴露 imm 行（imm=%r rej=%r）' % (nm, sorted(imm_m), rej_m))
        else:
            got = imm_m[nm]
            if got != (n, wd, e):
                bad.append('正例 %s 元素解析不符: got=%r want=%r' % (nm, got, (n, wd, e)))
    # 负例断言
    for nm in ('wt', 'et', 'extl', 'pt', 'vt', 'vol', 'it', 'iw'):
        if nm in imm_n:
            bad.append('负例 %s 不应被暴露为 imm（rej=%r）' % (nm, rej_n.get(nm)))
    for nm, want in [('wt', 'write'), ('et', 'escape'), ('pt', 'escape'), ('vt', 'init'),
                     ('it', 'write'), ('iw', 'escape')]:
        if nm in imm_n:
            continue
        if rej_n.get(nm) not in (want, None):
            bad.append('负例 %s rej 原因不符: got=%r want=%r' % (nm, rej_n.get(nm), want))
        elif nm not in rej_n:
            bad.append('负例 %s 缺 rej 诊断行（rej=%r）' % (nm, rej_n))
    print('[sdata] main imm: %r' % (imm_m,))
    print('[sdata] main rej: %r' % (rej_m,))
    print('[sdata] neg  imm: %r' % (imm_n,))
    print('[sdata] neg  rej: %r' % (rej_n,))
    if bad:
        print('== P2-A B-6 静态数据段只读解析 判据: FAIL ==')
        for b in bad:
            print('  - ' + b)
        return 1
    print('== P2-A B-6 静态数据段只读解析 判据: PASS ==')
    return 0


if __name__ == '__main__':
    sys.exit(main())
