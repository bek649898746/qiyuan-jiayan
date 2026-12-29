#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""check_mid_gvn_funcseg —— P2-A M4e 判据：函数级直线段 GVN（位 4 gvn；2026-12-29 · 虾米）。

口径（施工表 v2 · P2-A M4e · M2-2 函数级直线段）：
  * 在 M4d 的单 r11 段框架（终发相函数体前预扫 → 段结 → 发射期消费）中扩入 **纯整式 GVN 候选事件**（中端允(4) 开）：
    白名算术树递归后（后序 = 发射序）对「纯整GVN 且 依集 ≤16 槽」的二元根（加/减/乘/与/或/异或/移位/除/余）与一元根（非/位非）
    推 事件(序=3, 键=树, 宽)；与成员 load 同事件流、同单 r11 驻留 Belady 调度（无 r11 冲突）。
  * 键等价：中端提同树G（结构等价 + 码0 未抽象常量叶 比 节值表 值 + 宽同）；写 依赖槽 经 中端提依集G 击破驻留。
  * 段界屏障：调用/控制流（条件跳/跳/标号/返回/分支）/未知写/非白名形态 清驻留（不跨段复用）。
  * 消费：IR发节点体 入口（重放中 && 提开==0 && 提预开==0 && (允(2)||允(4))）：标 2 → 移寄存器/中端移64 取；
    标 1 → 递归原发 + 存。与 K4v/K5/K6 循环内 r11 互斥 fail-closed（提开!=0 让位）。
  * 开关：--no-mid-gvn / QCC_MID_OFF=gvn / --no-mid-all；--no-mid-cse 下 GVN 仍独立生效；[IR-STATS] mid gvn 计数；QCC_DBG_MID `[MID] gvn 存/取 节=`。
探针（全 C，gcc -O0 金标准）：
  fg：return 同语句 重复纯整式 (n*7+3)+(n*7+3)；
  fc：if 条件 重复 (n*5+1)==(n*5+1)（共享节点 冲突撤销 仅求正确）；
  fm：多等价类 (n*3+m*5)x2 + (m*3+n*5)x2；
  fl：循环内 跨语句 重复（体含成员 load p->a → K4v 拒 → 提开=0 → 本 pass 命中）；
  fb：if/else 两分支各自 重复（分支 独立段）；
  fbit：移位/位或 复合 重复 (n<<2|1)x2；
  f64：64 位 (n*7+3)x2（宽 8 → 中端移64 存/取）；
  fdiv：安全 除 (n/3+1)x2（除安 分母 常量非0）；
  fcall：调用 在 中间 作屏障（不跨调用 复用，输出==gcc）；
  fcut：循环内 中间 写 依赖槽 i 失效（不取旧值，输出==gcc）；
  fneg：一元 非 ~n 重复。
断言：
  1. -O0 / -O1 / -O2 / --no-mid-gvn / QCC_MID_OFF=gvn / --no-mid-all 运行输出+rc == gcc；
  2. -O2 产物 != --no-mid-gvn；--no-mid-gvn == QCC_MID_OFF=gvn；--no-mid-all == -O1；
  3. QCC_DBG_MID：-O2 有 `[MID] gvn 存 节=` >=4 与 `[MID] gvn 取 节=` >=4；[IR-STATS] mid gvn= 命中 >0；--no-mid-gvn 无 `[MID] gvn`；
     未设 env 无 `[MID] gvn`；
  4. --no-mid-cse 下 GVN 仍 命中（gvn 与 cse 独立）；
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
struct S { int a; };
int fg(int n) { return (n * 7 + 3) + (n * 7 + 3); }
int fc(int n) { if ((n * 5 + 1) == (n * 5 + 1)) return 1; return 0; }
int fm(int n, int m) { return (n * 3 + m * 5) + (n * 3 + m * 5) + (m * 3 + n * 5) + (m * 3 + n * 5); }
int fl(struct S *p, int n) {
    int i, t = 0, a, b;
    for (i = 0; i < n; i++) { t += p->a; a = i * 7 + 3; b = i * 7 + 3; t += a + b; }
    return t;
}
int fb(int n, int c) {
    if (c) return (n * 11 + 5) + (n * 11 + 5);
    return (n * 11 + 5) + (n * 11 + 5);
}
int fbit(int n) { return ((n << 2) | 1) + ((n << 2) | 1); }
long long f64(long long n) { return (n * 7 + 3) + (n * 7 + 3); }
int fdiv(int n) { return (n / 3 + 1) + (n / 3 + 1); }
int fneg(int n) { return (~n) + (~n); }
int fcut(struct S *p, int n) {
    int i, t = 0, a, b;
    for (i = 0; i < n; i++) { t += p->a; a = i * 9 + 3; i = i + 1; b = i * 9 + 3; t += a + b; }
    return t;
}
int fcall(int n) {
    int s = 0, k;
    for (k = 0; k < 3; k++) { s += fg(n * 7 + 3); s += (n * 7 + 3); }
    return s;
}
int main(void) {
    struct S s; s.a = 2;
    printf("%d %d %d %d\n", fg(5), fc(7), fm(3, 4), fl(&s, 4));
    printf("%d %d %lld %d %d %d %d\n", fb(5, 1), fb(5, 0), f64(9), fdiv(10), fneg(7), fcut(&s, 5), fcall(3));
    return 0;
}
'''


SRC_VOL = r'''#include <stdio.h>
volatile int gv = 3;
int fv(int n) { return (n * 7 + gv) + (n * 7 + gv); }
int main(void) { printf("%d\\n", fv(5)); return 0; }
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
    w = tmp_dir('qcc_midgvnfs')
    env = clean_env()
    bad = []
    sp = os.path.join(w, 'in_main.c')
    open(sp, 'w', encoding='ascii', newline='\n').write(SRC_MAIN)
    g = os.path.join(w, 'gcc.exe')
    gr = subprocess.run(['gcc', '-O0', '-w', sp, '-o', g], capture_output=True, timeout=120)
    if gr.returncode != 0:
        print('gcc 编译失败'); return 1
    gout = (subprocess.run([g], capture_output=True, timeout=30).stdout or b'').decode('utf-8', 'replace').strip().replace('\r', '')

    def rd(p):
        return open(p, 'rb').read() if os.path.exists(p) else None

    exes = {}
    for tag, flags in [('O0', ['-O0']), ('O1', ['-O1']), ('O2', ['-O2']), ('O2nogvn', ['-O2', '--no-mid-gvn']),
                       ('O2all', ['-O2', '--no-mid-all']), ('O2nocse', ['-O2', '--no-mid-cse'])]:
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
        if '[MID] gvn' in txt:
            bad.append('%s 未设 QCC_DBG_MID 却出现 [MID] gvn' % tag)
    e = dict(env); e['QCC_MID_OFF'] = 'gvn'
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
    rr2 = subprocess.run([cc, '-O2', '--no-mid-gvn', sp, '-o', os.path.join(w, 'in_dbgno.exe')], capture_output=True, env=e2, timeout=120)
    ndtxt = ((rr2.stdout or b'') + (rr2.stderr or b'')).decode('utf-8', 'replace')
    e3 = dict(env); e3['QCC_DBG_MID'] = '1'
    rr3 = subprocess.run([cc, '-O2', '--no-mid-cse', sp, '-o', os.path.join(w, 'in_dbg_nc.exe')], capture_output=True, env=e3, timeout=120)
    nctxt = ((rr3.stdout or b'') + (rr3.stderr or b'')).decode('utf-8', 'replace')
    # 2)
    if all(k in exes for k in ('O2', 'O2nogvn', 'O1', 'O2all', 'offenv')):
        if rd(exes['O2']) == rd(exes['O2nogvn']):
            bad.append('-O2 产物 == --no-mid-gvn 产物（无命中/无改写）')
        if rd(exes['O2nogvn']) != rd(exes['offenv']):
            bad.append('--no-mid-gvn != QCC_MID_OFF=gvn')
        if rd(exes['O2all']) != rd(exes['O1']):
            bad.append('--no-mid-all != -O1')
    else:
        bad.append('缺产物比较 exe: %r' % (sorted(exes.keys()),))
    # 3)
    nstore = len(re.findall(r'\[MID\]\s+gvn\s+存\s+节=', dtxt))
    nget = len(re.findall(r'\[MID\]\s+gvn\s+取\s+节=', dtxt))
    if nstore < 4 or nget < 4:
        bad.append('-O2 gvn 命中不足 (存=%d 取=%d, 期望 各>=4)' % (nstore, nget))
    m = re.search(r'\[IR-STATS\]\s+mid\s+.*?\bgvn=(\d+)/(\d+)', dtxt)
    if not m:
        bad.append('[IR-STATS] mid 缺 gvn= 字段')
    elif int(m.group(1)) <= 0:
        bad.append('[IR-STATS] mid gvn 命中 = %s (期望 >0)' % m.group(1))
    if '[MID] gvn' in ndtxt:
        bad.append('--no-mid-gvn 下仍出现 [MID] gvn 行')
    if not re.search(r'\[MID\]\s+gvn\s+取\s+节=', nctxt):
        bad.append('--no-mid-cse 下 gvn 无命中（应与 cse 独立）')
    # 4b) volatile 负例（全局 volatile 变量 参与 纯整式 重复 → 不 GVN）
    svp = os.path.join(w, 'in_vol.c')
    open(svp, 'w', encoding='ascii', newline='\n').write(SRC_VOL)
    gvol = os.path.join(w, 'gcc_vol.exe')
    grv = subprocess.run(['gcc', '-O0', '-w', svp, '-o', gvol], capture_output=True, timeout=120)
    if grv.returncode == 0:
        vout = (subprocess.run([gvol], capture_output=True, timeout=30).stdout or b'').decode('utf-8', 'replace').strip().replace('\r', '')
        ev = {}
        for tag, flags in [('O2', ['-O2']), ('O2nogvn', ['-O2', '--no-mid-gvn'])]:
            exe = os.path.join(w, 'vol_%s.exe' % tag)
            rrv = subprocess.run([cc] + flags + [svp, '-o', exe], capture_output=True, env=env, timeout=120)
            if rrv.returncode != 0 or not os.path.exists(exe):
                bad.append('vol/%s 编译 rc=%d' % (tag, rrv.returncode)); continue
            ev[tag] = exe
            rtv = subprocess.run([exe], capture_output=True, timeout=30)
            ov = (rtv.stdout or b'').decode('utf-8', 'replace').strip().replace('\r', '')
            if (rtv.returncode, ov) != (0, vout):
                bad.append('vol/%s 输出/rc != gcc: %r vs %r' % (tag, (rtv.returncode, ov), (0, vout)))
        if all(k in ev for k in ('O2', 'O2nogvn')) and rd(ev['O2']) != rd(ev['O2nogvn']):
            bad.append('vol: volatile 纯整式 仍 被 GVN（-O2 != --no-mid-gvn）')
        e4 = dict(env); e4['QCC_DBG_MID'] = '1'
        rr4 = subprocess.run([cc, '-O2', svp, '-o', os.path.join(w, 'vol_dbg.exe')], capture_output=True, env=e4, timeout=120)
        if '[MID] gvn' in ((rr4.stdout or b'') + (rr4.stderr or b'')).decode('utf-8', 'replace'):
            bad.append('vol: volatile 负例 仍出现 [MID] gvn 命中')
    else:
        bad.append('vol: gcc 编译失败')
    # 5) -c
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
    print('[gvnfs] 存=%d 取=%d stats=%s' % (nstore, nget, (m.group(0) if m else 'NONE')))
    if bad:
        print('== P2-A M4e 函数级直线段 GVN 判据: FAIL ==')
        for b in bad:
            print('  - ' + b)
        return 1
    print('== P2-A M4e 函数级直线段 GVN 判据: PASS ==')
    return 0


if __name__ == '__main__':
    sys.exit(main())
