#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""check_mid_g1_ra_readonly —— 1c-3a RA 只读接线判据（G1-a/b 台阶；位 16384 `ra` · 2026-12-30 虾米）。

口径（只读接线 stage 1：sha 必须零变化；G1-c/d 改号/回旧字节 属 1c-3b，仍留 check_mid_g1_ra_stage1 守）：
  R1 `--no-mid-ra` 选项存在：`cc --no-mid-ra -c probe` rc==0 且 不报 无法打开。
  R2 `-O2 -c`（QCC_DUMP=ra）：stderr 有 `[RA]` 行（不含 `[RA-ACTIVE]`），含 放行集 `r8` 与 `r9`；
     且 开 dump 与否 sha 相同（只读阶段零产物影响）。
  R3 `-O2` vs `-O2 --no-mid-ra` sha 相同（stage 1 未改号；3a 红线）。
  R4 `QCC_RA=1 -O2 -c` sha == `-O2 -c` sha 且 有 `[RA]` 行；`QCC_MID_OFF=ra` 产物 == `--no-mid-ra` 且 无 `[RA]` 行。
  R5 统计门：`-O2 -c`（QCC_IR_STATS=1）passes==run==分支数（含 16384）；`--no-mid-ra` passes 少 1 且 off 含 16384；`--no-mid-all` == `-O1` 字节。
  R6 位号表：中端位表 15 位 满（含 16384），check_mid_bit_registry PASS 隐含。

用法: python -X utf8 scripts/check_mid_g1_ra_readonly.py [--cc qcc_zh_seed.exe]
退出码: 0 = PASS / 1 = RED / 2 = 环境缺
"""
import argparse
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RT = os.path.join(REPO, 'srclib', 'qcc_rt.c')

PROBE = r'''#include <stdio.h>
int f(int a, int b, int c, int d, int e, int g, int h) {
    int t0 = a + b, t1 = c + d, t2 = e + g;
    int t3 = t0 * t1 + t2 * h;
    int t4 = t3 + t0 - t1 + t2;
    return t4 + t3 * 3 + t0;
}
int main(void) { printf("%d\n", f(1, 2, 3, 4, 5, 6, 7)); return 0; }
'''


def sha(p):
    return hashlib.sha256(open(p, 'rb').read()).hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(REPO, 'qcc_zh_seed.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(REPO, a.cc)
    if not os.path.exists(cc):
        print('[环境] 找不到编译器: %s' % cc)
        return 2
    env = dict(os.environ)
    env['QCC_RT_PATH'] = RT
    for k in list(env):
        if k.startswith('QCC_DBG') or k in ('QCC_CODEGEN', 'QCC_DUMP', 'QCC_MID_OFF', 'QCC_IR_STATS', 'QCC_MID_TRACE', 'QCC_RA'):
            env.pop(k, None)
    w = tempfile.mkdtemp(prefix='qcc_ra3a_')
    bad = []
    info = []
    try:
        src = os.path.join(w, 'probe.c')
        open(src, 'w', encoding='utf-8', newline='\n').write(PROBE)

        def run(tag, flags, ee=None):
            o = os.path.join(w, tag + '.o')
            e = dict(env)
            if ee:
                e.update(ee)
            r = subprocess.run([cc] + flags + ['-c', src, '-o', o], cwd=REPO, env=e, capture_output=True, timeout=180)
            out = ((r.stderr or b'') + (r.stdout or b'')).decode('utf-8', 'replace')
            h = sha(o) if (r.returncode == 0 and os.path.exists(o)) else None
            return r.returncode, out, h

        # R1 (-O2 --no-mid-ra 存在; 产物用于 R3 只读零变化对照)
        rc1, out1, h1 = run('nora', ['-O2', '--no-mid-ra'])
        if rc1 != 0 or '无法打开 --no-mid-ra' in out1:
            bad.append('R1 --no-mid-ra 不存在/失败 rc=%d %s' % (rc1, out1.strip().splitlines()[0][:80] if out1.strip() else ''))
        else:
            info.append('R1 --no-mid-ra 存在 rc=0')

        rc2, out2, h2 = run('o2', ['-O2'])
        if rc2 != 0:
            bad.append('R2 -O2 -c rc=%d' % rc2)
        rc3, out3, h3 = run('dump', ['-O2'], {'QCC_DUMP': 'ra'})
        ra_lines = [L for L in out3.splitlines() if ('[RA]' in L or ('[RA-' in L and 'ACTIVE' not in L))]
        if rc3 != 0 or not ra_lines:
            bad.append('R2 QCC_DUMP=ra 无 [RA] 快照行 (rc=%d)' % rc3)
        else:
            if not any(('r8' in L and 'r9' in L) for L in ra_lines):
                bad.append('R2 [RA] 行 未含 放行集 r8/r9')
            if h2 and h3 and h2 != h3:
                bad.append('R2 QCC_DUMP=ra 改了产物 sha')
            else:
                info.append('R2 [RA] 快照 可查 (%d 行, 含 r8/r9) 且 sha 不变 %s' % (len(ra_lines), (h2 or '')[:12]))

        # R3
        if h1 and h2 and h1 != h2:
            bad.append('R3 -O2 与 -O2 --no-mid-ra sha 不同 (stage1 必须 零变化)')
        elif h1 and h2:
            info.append('R3 -O2 == -O2 --no-mid-ra sha %s (只读接线 零变化)' % h2[:12])

        # R4
        rc4, out4, h4 = run('qra', ['-O2'], {'QCC_RA': '1'})
        if rc4 != 0 or not any('[RA]' in L for L in out4.splitlines()):
            bad.append('R4 QCC_RA=1 无 [RA] 行 rc=%d' % rc4)
        if h4 and h2 and h4 != h2:
            bad.append('R4 QCC_RA=1 改了产物 sha')
        rc5, out5, h5 = run('offra', ['-O2'], {'QCC_MID_OFF': 'ra'})
        if h5 and h1 and h5 != h1:
            bad.append('R4 QCC_MID_OFF=ra 产物 != --no-mid-ra 产物')
        if any('[RA]' in L for L in out5.splitlines()):
            bad.append('R4 QCC_MID_OFF=ra 仍有 [RA] 行')

        # R5
        rc6, out6, _ = run('stats', ['-O2'], {'QCC_IR_STATS': '1'})
        rc7, out7, _ = run('stats_nora', ['-O2', '--no-mid-ra'], {'QCC_IR_STATS': '1'})
        m6 = re.search(r'\[IR-STATS\]\s+mid\s+opt=2\s+off=(\d+)\s+passes=(\d+)\s+run=(\d+)', out6)
        m7 = re.search(r'\[IR-STATS\]\s+mid\s+opt=2\s+off=(\d+)\s+passes=(\d+)\s+run=(\d+)', out7)
        if not m6:
            bad.append('R5 -O2 缺 [IR-STATS] mid 行')
        else:
            off6, p6, r6 = int(m6.group(1)), int(m6.group(2)), int(m6.group(3))
            info.append('R5 -O2 off=%d passes=%d run=%d' % (off6, p6, r6))
            if p6 != r6:
                bad.append('R5 passes(%d) != run(%d)' % (p6, r6))
            if p6 < 15:
                bad.append('R5 passes=%d < 15 (16384 分支 未计入)' % p6)
        if not m7:
            bad.append('R5 --no-mid-ra 缺 [IR-STATS] mid 行')
        else:
            off7, p7, r7 = int(m7.group(1)), int(m7.group(2)), int(m7.group(3))
            info.append('R5 --no-mid-ra off=%d passes=%d run=%d' % (off7, p7, r7))
            if (off7 & 16384) == 0:
                bad.append('R5 --no-mid-ra off=%d 不含 16384' % off7)
            if m6 and p7 != int(m6.group(2)) - 1:
                bad.append('R5 --no-mid-ra passes=%d != -O2 passes-1' % p7)
        rc8, out8, h8 = run('all', ['-O2', '--no-mid-all'])
        rc9, out9, h9 = run('o1', ['-O1'])
        if h8 and h9 and h8 != h9:
            bad.append('R5 --no-mid-all != -O1 字节')
    finally:
        shutil.rmtree(w, ignore_errors=True)
    for x in info:
        print('[info] ' + x)
    if bad:
        for b in bad:
            print('[FAIL] ' + b)
        print('== 1c-3a RA 只读接线 判据: RED ==')
        return 1
    print('== 1c-3a RA 只读接线 判据: PASS ==')
    return 0


if __name__ == '__main__':
    sys.exit(main())
