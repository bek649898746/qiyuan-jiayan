#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""check_bench_calls_slow —— D9 新尺暴露的 -O1 回归判据（待修缺陷复现 · open）

背景（D9 换尺 v2 · 2026-12-22）：旧尺 loopsum 测不出含「间接调用 + 直调」的热循环；
新尺 bench/calls.c 上三态（off / peep / optfull）实测：
  off 114.91ms → peep 174.91ms（+52%）→ optfull 248.40ms（+116%）——显著变慢。
根因线索：raw(-S→asm_zh 不过 opt) 113ms；peep 循环指令更少；--no-<pass> 均不恢复；
G6.16/G6.45/当前 opt_zh 对同输入 171/250/183 跳档 → 代码布局/对齐敏感（待修）。

本判据复现：编译 bench/calls.c 三态，各跑 5 次取 median；
  peep 或 optfull 的 median > off * 1.15 ⟹ RED（预期当前 RED，修好后转绿）。

用法: python -X utf8 scripts/check_bench_calls_slow.py [--cc qcc_zh_seed.exe] [--runs 5]
退出码: 0 = 已修（无显著变慢）/ 1 = RED（回归仍在）
"""
import argparse
import os
import shutil
import statistics
import subprocess
import sys
import tempfile
import time

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from qcc_codegen import ENV_VAR as _QCGEN  # noqa: E402

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
QCC_DEFAULT = os.path.join(REPO, 'qcc_zh_seed.exe')
OPT = os.path.join(REPO, 'opt_zh.exe')
ASM = os.path.join(REPO, 'asm_zh.exe')
SRC = os.path.join(REPO, 'bench', 'calls.c')


def build(cc, state, w, env):
    out = os.path.join(w, 'calls_%s.exe' % state)
    if state == 'off':
        r = subprocess.run([cc, SRC, '-o', out], capture_output=True, env=env, timeout=180)
        if r.returncode != 0:
            raise SystemExit('off compile fail: %s' % ((r.stderr or b'')[:300]))
        return out
    d = os.path.join(w, 'w_' + state)
    os.makedirs(d, exist_ok=True)
    shutil.copyfile(SRC, os.path.join(d, 'calls.c'))
    cmd = [cc, '-S'] + (['--no-meta'] if state == 'peep' else []) + ['calls.c']
    r = subprocess.run(cmd, cwd=d, capture_output=True, env=env, timeout=180)
    if r.returncode != 0:
        raise SystemExit('%s -S fail: %s' % (state, ((r.stdout or b'') + (r.stderr or b''))[:300]))
    r = subprocess.run([OPT, 'a.exe.asm', '-o', 'o.asm'] + (['--peep-only'] if state == 'peep' else []),
                       cwd=d, capture_output=True, env=env, timeout=180)
    if r.returncode != 0:
        raise SystemExit('%s opt_zh fail' % state)
    r = subprocess.run([ASM, 'o.asm', '-o', out], cwd=d, capture_output=True, env=env, timeout=180)
    if r.returncode != 0:
        raise SystemExit('%s asm_zh fail' % state)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=QCC_DEFAULT)
    ap.add_argument('--runs', type=int, default=5)
    a = ap.parse_args()
    cc = os.path.abspath(a.cc)
    for p in (cc, OPT, ASM, SRC):
        if not os.path.exists(p):
            print('[RED] 缺文件: %s' % p)
            return 1
    env = dict(os.environ)
    env['QCC_RT_PATH'] = os.path.join(REPO, 'srclib', 'qcc_rt.c')
    for k in (_QCGEN, 'QCC_TEST_BIN', 'QCC_DBG_TIME'):
        env.pop(k, None)
    tmp = tempfile.mkdtemp(prefix='chk_calls_slow_')
    med = {}
    out0 = None
    try:
        for st in ('off', 'peep', 'optfull'):
            exe = build(cc, st, tmp, env)
            ts = []
            for i in range(a.runs + 1):
                t = time.perf_counter()
                rr = subprocess.run([exe], capture_output=True, timeout=120, env=env)
                dt = (time.perf_counter() - t) * 1000.0
                if rr.returncode != 0:
                    print('[RED] %s rc=%d' % (st, rr.returncode))
                    return 1
                o = (rr.stdout or b'').strip()
                if st == 'off':
                    if out0 is None:
                        out0 = o
                    elif o != out0:
                        print('[RED] 输出不一致 %r != %r' % (o, out0))
                        return 1
                elif o != out0:
                    print('[RED] 输出不一致 %r != %r' % (o, out0))
                    return 1
                if i >= 1:
                    ts.append(dt)
            med[st] = statistics.median(ts)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    off = med['off']
    print('CALLS_SLOW off=%.2fms peep=%.2fms (%+.1f%%) optfull=%.2fms (%+.1f%%) out=%r'
          % (off, med['peep'], (med['peep'] - off) * 100.0 / off,
             med['optfull'], (med['optfull'] - off) * 100.0 / off, out0))
    bad = []
    for st in ('peep', 'optfull'):
        if med[st] > off * 1.15:
            bad.append('%s=%.2fms > off*1.15=%.2fms' % (st, med[st], off * 1.15))
    if bad:
        print('[RED] D9 calls.c -O1 显著变慢回归仍在: ' + '; '.join(bad))
        print('      线索: 布局/对齐敏感（raw -S→asm_zh≈off；--no-<pass> 不恢复；不同 opt 版本跳档）—— 登记 ROAD-20261222-BENCH-CALLS-SLOW')
        return 1
    print('== calls.c -O1 回归已消除（peep/optfull <= off*1.15）==')
    return 0


if __name__ == '__main__':
    sys.exit(main())
