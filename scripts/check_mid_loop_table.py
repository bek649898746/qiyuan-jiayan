#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""check_mid_loop_table —— 1d-1a 环侧表只读（per-loop 结构：循环头/回边源/嵌套深度/出口集）判据（2026-12-29 虾米 · 批次 1）。

口径（位 8192 `loop`；`--no-mid-loop` / `QCC_MID_OFF=loop` / `--no-mid-all` / `-O1` 关）：
  L1 `-O2 -c`（QCC_IR_STATS=1）：`[IR-STATS] mid` 行 末 含 `lp=<环数> lpx=<出口总>`（真先红：今天无 lp= 字段）。
  L2 环数 == 手算（探针 5 环：while 1 + for 1 + 嵌套 for 2 + goto 1）；lpx == 手算 5（每环 1 出口）。
  L3 `QCC_DBG_LOOP=1`：`[LOOP]` 行 数 == lp；存在 深=2（嵌套内环）；每行 出数 >= 1；行内 头/锁 为 块号 >= 0。
  L4 只读旁写（零字节）：`-O2 --no-mid-loop -c` 的 `.o` sha == `-O2 -c` 的 `.o` sha，且 该 次 lp=0 lpx=0。
  L5 红线 3：`-O2 --no-mid-all -c` 的 `.o` sha == `-O1 -c` 的 `.o` sha（不倒退）。
  L6 env 开关：`QCC_MID_OFF=loop -O2 -c` → lp=0 且 `.o` sha == `-O2 -c` 的 sha。
  L7 门控：`-O1 -c`（QCC_IR_STATS=1）不 打 `[IR-STATS] mid` 行（-O1 永不跑中端）。

用法: python -X utf8 scripts/check_mid_loop_table.py [--cc qcc_zh_seed.exe]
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
int f(int n) {
    int i = 0, j = 0, s = 0;
    while (i < n) { s += i; i++; }
    for (j = 0; j < n; j++) { s += j; }
    for (i = 0; i < n; i++) { for (j = 0; j < n; j++) { s += i * j; } }
Ltop: if (i >= n) goto Lend;
    s += i; i++;
    goto Ltop;
Lend:
    return s;
}
int main(void) { printf("%d\n", f(5)); return 0; }
'''
EXP_LP = 5
EXP_LPX = 5


def parse_stats(out):
    for L in out.splitlines():
        if '[IR-STATS] mid ' in L:
            m = re.search(r'passes=(\d+)\s+run=(\d+)', L)
            m2 = re.search(r'\blp=(\d+)\s+lpx=(\d+)', L)
            if m2:
                return int(m2.group(1)), int(m2.group(2)), L, (m is not None)
            return None, None, L, (m is not None)
    return None, None, None, False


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
        if k.startswith('QCC_DBG') or k in ('QCC_CODEGEN', 'QCC_DUMP', 'QCC_MID_OFF', 'QCC_IR_STATS', 'QCC_MID_TRACE'):
            env.pop(k, None)
    work = tempfile.mkdtemp(prefix='qcc_looptb_')
    bad = []
    info = []
    try:
        src = os.path.join(work, 'loop_tbl.c')
        open(src, 'w', encoding='utf-8', newline='\n').write(PROBE)

        def run(tag, flags, extra_env=None):
            o = os.path.join(work, tag + '.o')
            e = dict(env)
            if extra_env:
                e.update(extra_env)
            r = subprocess.run([cc] + flags + ['-c', src, '-o', o], cwd=REPO, env=e,
                               capture_output=True, timeout=180)
            out = ((r.stdout or b'') + (r.stderr or b'')).decode('utf-8', 'replace')
            sha = hashlib.sha256(open(o, 'rb').read()).hexdigest() if (r.returncode == 0 and os.path.exists(o)) else None
            return r.returncode, out, sha

        # L1/L2: -O2 环侧表 统计
        rc, out, sha2 = run('o2', ['-O2'], {'QCC_IR_STATS': '1'})
        lp, lpx, line, has_pr = parse_stats(out)
        if rc != 0:
            bad.append('L1 -O2 -c rc=%d' % rc)
        if not has_pr:
            bad.append('L1 [IR-STATS] mid 行 缺 passes=/run=')
        if lp is None:
            bad.append('L1 [IR-STATS] mid 行 无 lp=/lpx= 字段（环侧表 未落）')
        else:
            info.append('L1 lp=%d lpx=%d' % (lp, lpx))
            if lp != EXP_LP:
                bad.append('L2 环数 lp=%d != 手算 %d' % (lp, EXP_LP))
            if lpx != EXP_LPX:
                bad.append('L2 出口总 lpx=%d != 手算 %d' % (lpx, EXP_LPX))

        # L3: DBG 逐环
        rc3, out3, _ = run('dbg', ['-O2'], {'QCC_IR_STATS': '1', 'QCC_DBG_LOOP': '1'})
        loops = []
        for L in out3.splitlines():
            m = re.search(r'\[LOOP\]\s+i=(\d+)\s+头=(-?\d+)\s+锁=(-?\d+)\s+深=(\d+)\s+出数=(\d+)', L)
            if m:
                loops.append(tuple(int(x) for x in m.groups()))
        info.append('L3 [LOOP] 行=%d' % len(loops))
        if lp is not None and len(loops) != lp:
            bad.append('L3 [LOOP] 行数 %d != lp %d' % (len(loops), lp))
        if not any(x[3] == 2 for x in loops):
            bad.append('L3 无 深=2 的 嵌套 环（[LOOP] 深度 未反映 嵌套）')
        if any(x[4] < 1 for x in loops):
            bad.append('L3 有 出数<1 的环（每个 真回边 自然循环 至少 1 出口）')
        if any(x[1] < 0 or x[2] < 0 for x in loops):
            bad.append('L3 头/锁 块号 出现 负值')
        if len(loops) == lp and sum(x[4] for x in loops) != lpx:
            bad.append('L3 逐环 出数 和 != lpx')

        # L4: --no-mid-loop 零字节 + lp=0
        rc4, out4, sha4 = run('nolp', ['-O2', '--no-mid-loop'], {'QCC_IR_STATS': '1'})
        lp4, lpx4, _, _ = parse_stats(out4)
        if rc4 != 0:
            bad.append('L4 --no-mid-loop rc=%d' % rc4)
        if lp4 is not None and (lp4 != 0 or (lpx4 or 0) != 0):
            bad.append('L4 --no-mid-loop 仍 有 环侧表 lp=%s lpx=%s（应 0/0）' % (lp4, lpx4))
        elif lp4 is None and lp is not None:
            bad.append('L4 --no-mid-loop 缺 lp= 字段')
        if sha2 and sha4 and sha2 != sha4:
            bad.append('L4 --no-mid-loop 产物 != -O2 产物（环侧表 应 只读旁写 零字节）')

        # L5: --no-mid-all == -O1
        rc5, out5, sha5 = run('all', ['-O2', '--no-mid-all'])
        rc1, out1, sha1 = run('o1', ['-O1'])
        if rc5 != 0 or rc1 != 0:
            bad.append('L5 rc: --no-mid-all=%d -O1=%d' % (rc5, rc1))
        if sha1 and sha5 and sha1 != sha5:
            bad.append('L5 --no-mid-all != -O1 字节（红线 3 破）')

        # L6: QCC_MID_OFF=loop
        rc6, out6, sha6 = run('envloop', ['-O2'], {'QCC_IR_STATS': '1', 'QCC_MID_OFF': 'loop'})
        lp6, lpx6, _, _ = parse_stats(out6)
        if rc6 != 0:
            bad.append('L6 QCC_MID_OFF=loop rc=%d' % rc6)
        if lp6 is not None and lp6 != 0:
            bad.append('L6 QCC_MID_OFF=loop lp=%d != 0' % lp6)
        if sha2 and sha6 and sha2 != sha6:
            bad.append('L6 QCC_MID_OFF=loop 产物 != -O2 产物（应 零字节）')

        # L7: -O1 不跑中端
        rc7, out7, _ = run('o1stats', ['-O1'], {'QCC_IR_STATS': '1'})
        if rc7 != 0:
            bad.append('L7 -O1 rc=%d' % rc7)
        if '[IR-STATS] mid ' in out7:
            bad.append('L7 -O1 打了 [IR-STATS] mid 行（中端应 永不 在 -O1 跑）')
    finally:
        shutil.rmtree(work, ignore_errors=True)
    for x in info:
        print('[info] ' + x)
    if bad:
        for b in bad:
            print('[FAIL] ' + b)
        print('== 1d-1a 环侧表只读 判据: RED ==')
        return 1
    print('== 1d-1a 环侧表只读 判据: PASS ==')
    return 0


if __name__ == '__main__':
    sys.exit(main())
