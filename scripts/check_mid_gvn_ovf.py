#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""check_mid_gvn_ovf —— P2-A M4e 判据：溢出检查整数 GVN（位 4 gvn · M2-1；2026-12-29 · 虾米）。

口径（施工表 v2 · P2-A M4e · M2-1）：
  * 语义论证：`溢出检查 开;` 下有符号 + / - / * 节点记 溢出查标，码生成发 溢值成/溢半属（算后 jno 跳过 ud2 硬陷阱）。
    直线段内（首求值 支配 复发 求值、中间无 屏障 写 依赖槽）首求值 若 trap 则 后不执行；若不 trap 则 复发 同操作数 同结果 不再 trap
    ⟹ 复发 跳过 该子树（含 内层 溢检）不改变 可观测语义。
  * 实现：中端提纯整G（允许 溢出查标；同 纯整 但 不拒 溢检；仅 GVN 候选/同树 用，hoist/if-PRE 仍 用 中端提纯整 拒 溢检）；
    函数级 段扫（M4e）对 纯整 二元/一元根 推 GVN 候选（含 溢检 节点 不再当 屏障）；单 r11 驻留 与 成员 load 统一调度。
  * 开关：--no-mid-gvn / QCC_MID_OFF=gvn / --no-mid-all；QCC_DBG_MID `[MID] gvn 存/取 节=`；[IR-STATS] mid gvn=。
探针 SRC_OVF（含 `溢出检查 开;` 顶行，qcc 编；gcc 期待 用 去 pragma 行 的 ascii 副本 — 不溢 语义同）：
  ov: (n*7+3)+(n*7+3)（溢检 式 重复 → GVN 存/取）；ov64: 64 位 同形；ovdiv: (n/3+1)x2（安全 除 常量分母）；
  ovneg: (~n)+(~n)；ovcall: ov(n+1)+(n+1)（调用 屏障 不跨复用，仅求正确）。
探针 SRC_TRAP（含 pragma）：ovt(n) = (n+1)+1；main：无参 x=5（不溢 → 7）、带参 x=INT_MAX（n+1 溢出 → ud2 trap，rc != 0）。
断言：
  1. SRC_OVF：-O0/-O1/-O2/--no-mid-gvn/QCC_MID_OFF=gvn/--no-mid-all 运行输出+rc == gcc 期待；
  2. -O2 产物 != --no-mid-gvn；--no-mid-gvn == QCC_MID_OFF=gvn；--no-mid-all == -O1；
  3. QCC_DBG_MID：-O2 有 `[MID] gvn 存` >=2 / `[MID] gvn 取` >=2；[IR-STATS] mid gvn 命中 >0；--no-mid-gvn 无 `[MID] gvn`；
  4. SRC_TRAP：-O2 与 --no-mid-gvn：无参 输出 7（== gcc 期待）；带参 rc != 0（trap 不误抑制）；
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

SRC_OVF = '''溢出检查 开;
#include <stdio.h>
int ov(int n) { return (n * 7 + 3) + (n * 7 + 3); }
long long ov64(long long n) { return (n * 5 + 1) + (n * 5 + 1); }
int ovdiv(int n) { return (n / 3 + 1) + (n / 3 + 1); }
int ovneg(int n) { return (~n) + (~n); }
int ovcall(int n) { return ov(n + 1) + (n + 1); }
int main(void) {
    printf("%d %lld %d %d %d\\n", ov(5), ov64(7), ovdiv(10), ovneg(7), ovcall(3));
    return 0;
}
'''

SRC_TRAP = '''溢出检查 开;
#include <stdio.h>
int ovt(int n) { return (n + 1) + 1; }
int main(int argc, char **argv) {
    int x = 5;
    if (argc > 1) x = 2147483647;
    printf("%d\\n", ovt(x));
    return 0;
}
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
    w = tmp_dir('qcc_midgvnovf')
    env = clean_env()
    bad = []

    def rd(p):
        return open(p, 'rb').read() if os.path.exists(p) else None

    def gcc_strip(src, tag, extra=None):
        gsrc = re.sub(r'^溢出检查\s+开;\s*$', '', src, flags=re.M)
        sp = os.path.join(w, 'gcc_%s.c' % tag)
        open(sp, 'w', encoding='ascii', newline='\n').write(gsrc)
        g = os.path.join(w, 'gcc_%s.exe' % tag)
        gr = subprocess.run(['gcc', '-O0', '-w', sp, '-o', g], capture_output=True, timeout=120)
        if gr.returncode != 0:
            return None
        return (subprocess.run([g] + (extra or []), capture_output=True, timeout=30).stdout or b'').decode('utf-8', 'replace').strip().replace('\r', '')

    sp = os.path.join(w, 'in_ovf.c')
    open(sp, 'w', encoding='utf-8', newline='\n').write(SRC_OVF)
    gout = gcc_strip(SRC_OVF, 'ovf')
    if gout is None:
        print('gcc 编译(去 pragma)失败'); return 1
    exes = {}
    for tag, flags in [('O0', ['-O0']), ('O1', ['-O1']), ('O2', ['-O2']), ('O2nogvn', ['-O2', '--no-mid-gvn']),
                       ('O2all', ['-O2', '--no-mid-all'])]:
        exe = os.path.join(w, 'in_%s.exe' % tag)
        rr = subprocess.run([cc] + flags + [sp, '-o', exe], capture_output=True, env=env, timeout=120)
        txt = ((rr.stdout or b'') + (rr.stderr or b'')).decode('utf-8', 'replace')
        if rr.returncode != 0 or not os.path.exists(exe):
            bad.append('%s 编译 rc=%d %s' % (tag, rr.returncode, txt[-200:]))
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
            bad.append('dbg 输出/rc != gcc')
    e2 = dict(env); e2['QCC_DBG_MID'] = '1'
    rr2 = subprocess.run([cc, '-O2', '--no-mid-gvn', sp, '-o', os.path.join(w, 'in_dbgno.exe')], capture_output=True, env=e2, timeout=120)
    ndtxt = ((rr2.stdout or b'') + (rr2.stderr or b'')).decode('utf-8', 'replace')
    if all(k in exes for k in ('O2', 'O2nogvn', 'O1', 'O2all', 'offenv')):
        if rd(exes['O2']) == rd(exes['O2nogvn']):
            bad.append('-O2 产物 == --no-mid-gvn 产物（无命中/无改写）')
        if rd(exes['O2nogvn']) != rd(exes['offenv']):
            bad.append('--no-mid-gvn != QCC_MID_OFF=gvn')
        if rd(exes['O2all']) != rd(exes['O1']):
            bad.append('--no-mid-all != -O1')
    else:
        bad.append('缺产物比较 exe: %r' % (sorted(exes.keys()),))
    nstore = len(re.findall(r'\[MID\]\s+gvn\s+存\s+节=', dtxt))
    nget = len(re.findall(r'\[MID\]\s+gvn\s+取\s+节=', dtxt))
    if nstore < 2 or nget < 2:
        bad.append('-O2 溢检 gvn 命中不足 (存=%d 取=%d, 期望 各>=2)' % (nstore, nget))
    m = re.search(r'\[IR-STATS\]\s+mid\s+.*?\bgvn=(\d+)/(\d+)', dtxt)
    if not m:
        bad.append('[IR-STATS] mid 缺 gvn= 字段')
    elif int(m.group(1)) <= 0:
        bad.append('[IR-STATS] mid gvn 命中 = %s (期望 >0)' % m.group(1))
    if '[MID] gvn' in ndtxt:
        bad.append('--no-mid-gvn 下仍出现 [MID] gvn 行')
    # SRC_TRAP
    st = os.path.join(w, 'in_trap.c')
    open(st, 'w', encoding='utf-8', newline='\n').write(SRC_TRAP)
    tg = gcc_strip(SRC_TRAP, 'trap')
    if tg is None or tg != '7':
        bad.append('SRC_TRAP gcc 期待异常: %r' % (tg,))
    for tag, flags in [('O2', ['-O2']), ('O2nogvn', ['-O2', '--no-mid-gvn'])]:
        exe = os.path.join(w, 'trap_%s.exe' % tag)
        rr = subprocess.run([cc] + flags + [st, '-o', exe], capture_output=True, env=env, timeout=120)
        if rr.returncode != 0 or not os.path.exists(exe):
            bad.append('trap/%s 编译 rc=%d' % (tag, rr.returncode))
            continue
        r0 = subprocess.run([exe], capture_output=True, timeout=30)
        o0 = (r0.stdout or b'').decode('utf-8', 'replace').strip().replace('\r', '')
        if (r0.returncode, o0) != (0, '7'):
            bad.append('trap/%s 无参 输出/rc != (0,"7"): %r' % (tag, (r0.returncode, o0)))
        r1 = subprocess.run([exe, 'trap'], capture_output=True, timeout=30)
        if r1.returncode == 0:
            bad.append('trap/%s 带参 INT_MAX+1 未 trap (rc=0, out=%r)' % (tag, (r1.stdout or b'').decode('utf-8', 'replace')[:60]))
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
    print('[gvnovf] 存=%d 取=%d stats=%s' % (nstore, nget, (m.group(0) if m else 'NONE')))
    if bad:
        print('== P2-A M4e 溢检整数 GVN 判据: FAIL ==')
        for b in bad:
            print('  - ' + b)
        return 1
    print('== P2-A M4e 溢检整数 GVN 判据: PASS ==')
    return 0


if __name__ == '__main__':
    sys.exit(main())
