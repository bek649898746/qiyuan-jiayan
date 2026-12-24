#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""run_orphan_checks —— G1.5 孤儿 check「可跑该接线」统一 runner（2026-12-20）。

分类清单：`scripts/orphan_check_classes.tsv`（三分类：wire / old_gen / oneshot）。
本 runner **只跑 class=wire** 的孤儿 check（实测 rc=0 的可跑判据），全部 rc=0 才退出 0
（`FAIL=0`）；old_gen（引旧世代/缺旧件）与 oneshot（一次性取证/复现器/重型超探测预算）不入默认 runner。

超时预算：默认 120s；`TIMEOUT_BUDGET` 覆盖已知重型判据 ——
  · `check_neg_anchors.py`: 1800s（已实测 >120s；历史全量 724s；`run_tests_zh.py` 闸③ 同口径 1800s）。
  （check_neg_anchors 属 CI 可达、不在孤儿表内；预算同时给审计/后续扩表使用，并由
   `scripts/orphan_classes_gate.py` 校验。）

用法:
  python -X utf8 scripts/run_orphan_checks.py [--parallel 3] [--only a,b] [--list]
退出码: 0 = 全部 PASS（FAIL=0） / 1 = 至少一项 FAIL
"""
import argparse
import io
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TSV = os.path.join(REPO, 'scripts', 'orphan_check_classes.tsv')
DEFAULT_TIMEOUT = 120
TIMEOUT_BUDGET = {
    'check_neg_anchors.py': 1800,   # 实测 >120s（历史 724s）；闸③ 同口径
}


def load_wire():
    rows = []
    for ln in io.open(TSV, encoding='utf-8').read().splitlines():
        if not ln.strip() or ln.startswith('#'):
            continue
        parts = ln.split('\t')
        if len(parts) < 6:
            continue
        if parts[1] == 'wire':
            try:
                ts = int(float(parts[5]))
            except Exception:
                ts = DEFAULT_TIMEOUT
            rows.append((parts[0], ts if ts > 0 else DEFAULT_TIMEOUT))
    return rows


def run_one(rel, timeout_s, env):
    base = os.path.basename(rel)
    timeout_s = TIMEOUT_BUDGET.get(base, timeout_s or DEFAULT_TIMEOUT)
    t0 = time.time()
    try:
        r = subprocess.run([sys.executable, '-X', 'utf8', os.path.join(REPO, rel)],
                           cwd=REPO, env=env, stdin=subprocess.DEVNULL,
                           capture_output=True, timeout=timeout_s)
        rc = r.returncode
        out = (r.stdout or b'')[-1500:].decode('utf-8', 'replace') + (r.stderr or b'')[-1000:].decode('utf-8', 'replace')
    except subprocess.TimeoutExpired:
        rc = -99
        out = 'TIMEOUT after %ss' % timeout_s
    except Exception as e:
        rc = -98
        out = 'EXC %r' % (e,)
    return rel, rc, time.time() - t0, out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--parallel', type=int, default=3)
    ap.add_argument('--only', default=None, help='逗号分隔脚本名（只跑这些 wire 项）')
    ap.add_argument('--list', action='store_true')
    ap.add_argument('--show-fail', action='store_true')
    a = ap.parse_args()
    wire = load_wire()
    if a.only:
        want = set(x.strip() for x in a.only.split(',') if x.strip())
        wire = [(r, ts) for r, ts in wire if r in want or os.path.basename(r) in want]
    if a.list:
        for r, ts in wire:
            print(r)
        print('wire total=%d' % len(wire))
        return 0
    env = dict(os.environ)
    v1 = os.path.join(REPO, 'qcc_zh_v1.exe')
    if 'QCC_TEST_BIN' not in env and os.path.exists(v1):
        env['QCC_TEST_BIN'] = v1
    env.setdefault('PYTHONUTF8', '1')
    env.setdefault('PYTHONIOENCODING', 'utf-8')
    ws = max(1, a.parallel)
    t0 = time.time()
    fails = []
    if ws == 1:
        results = [run_one(r, ts, env) for r, ts in wire]
    else:
        results = []
        with ThreadPoolExecutor(max_workers=ws) as ex:
            futs = [ex.submit(run_one, r, ts, env) for r, ts in wire]
            for f in as_completed(futs):
                results.append(f.result())
    for rel, rc, sec, out in sorted(results):
        ok = (rc == 0)
        print('%s %-50s rc=%-4d %.1fs' % ('PASS' if ok else 'FAIL', os.path.basename(rel), rc, sec))
        if not ok:
            fails.append((rel, rc, out))
            if a.show_fail:
                print('     tail: ' + ' | '.join([x for x in out.strip().split('\n') if x.strip()][-3:])[:400])
    total = len(results)
    print('ORPHAN_RUNNER total=%d PASS=%d FAIL=%d wall=%.1fs parallel=%d'
          % (total, total - len(fails), len(fails), time.time() - t0, ws))
    if fails:
        for rel, rc, _out in fails:
            print('  FAIL', os.path.basename(rel), 'rc=%d' % rc)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
