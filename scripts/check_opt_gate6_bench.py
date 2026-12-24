#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""check_opt_gate6_bench —— Gate 6·bench 三态开/关差值判据（换尺 v2 · 2026-12-22）

读取 `bench/reference_<ccsha8>_<opt态>_<gccver>_<n>.json`（`tools/gold_metrics.py` 产出），
以「基准集 v2 suite（≥5 个独立程序）」为尺：
  1. 三态 reference 必须存在、schema=jiayan-bench-reference/2、n_samples >= min_n（默认 10）、
     eligible_for_external=True、B3_suite_runtime_ms.programs >= 5；
  2. 每个程序：qcc rc==0、stdout 非空、result_equal == True（gcc -O0 逐字节对照）；
     **不再硬编码 `LOOPSUM 700000000`**（换尺 v2：任何程序名/输出均按 result_equal 判）；
  3. 每个程序报 off / peep / optfull 的 median[95%CI]，以及两两差值 Δ 与 bootstrap 95%CI：
     - Δ 的 95%CI 含 0 ⟹ **记 0**（落进噪声里，不算收益）；
     - Δ 的 95%CI 上界 < 0 ⟹ 显著收益；
     - Δ 的 95%CI 下界 > 0 ⟹ **显著慢**（打印 `[WARN]` 并列入汇总，登记台账待修；
       判据 PASS 只代表「数据契约 + 正确性」成立，**不代表收益** —— 递刀 2026-12-22 A.3）；
  4. 判据集 PASS 是「正确性/数据完整」；收益以逐程序 Δ[95%CI] 一栏为准（Δ 落 CI = 记 0）。

用法: python -X utf8 scripts/check_opt_gate6_bench.py [--sha A92C2567] [--min-n 10]
退出码: 0 = PASS / 1 = RED
"""
import argparse
import glob
import io
import json
import os
import random
import re
import statistics
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BENCH = os.path.join(ROOT, 'bench')
STATES = ('off', 'peep', 'optfull')
MIN_PROGRAMS = 5


def expected_sha():
    p = os.path.join(ROOT, 'scripts', 'build_zh.ps1')
    try:
        t = io.open(p, encoding='utf-8-sig').read()
        m = re.search(r"^\$expected = '([0-9A-F]{8})'", t, re.M)
        if m:
            return m.group(1)
    except Exception:
        pass
    return None


def latest_ref(sha, state):
    pat = os.path.join(BENCH, 'reference_%s_%s_*.json' % (sha, state))
    files = glob.glob(pat)
    best = None
    for f in files:
        m = re.search(r'_(\d+)\.json$', f)
        n = int(m.group(1)) if m else 0
        if best is None or n > best[0]:
            best = (n, f)
    return best[1] if best else None


def boot_diff_ci(a, b, rounds=2000):
    """median(a) - median(b) 的 bootstrap 95%CI（独立重采样，固定种子可复算）。"""
    a = [float(x) for x in a]
    b = [float(x) for x in b]
    if not a or not b:
        return None, None, None
    rnd = random.Random(1)
    boots = []
    for _ in range(rounds):
        sa = rnd.choices(a, k=len(a))
        sb = rnd.choices(b, k=len(b))
        boots.append(statistics.median(sa) - statistics.median(sb))
    boots.sort()
    lo = boots[int(0.025 * len(boots))]
    hi = boots[int(0.975 * len(boots))]
    return statistics.median(a) - statistics.median(b), lo, hi


def classify(delta, lo, hi):
    if lo > 0:
        return '显著慢'
    if hi < 0:
        return '显著收益'
    return '记0'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--sha', default=None)
    ap.add_argument('--min-n', type=int, default=10)
    a = ap.parse_args()
    sha = a.sha or expected_sha()
    if not sha:
        print('[RED] 无法确定 qcc sha8（--sha 未给且 build_zh.ps1 无 $expected）')
        return 1
    bad = []
    ok_rows = {}
    suite_names = None
    for st in STATES:
        f = latest_ref(sha, st)
        if not f:
            bad.append('%s: 缺 reference_%s_%s_*.json' % (st, sha, st))
            continue
        j = json.load(io.open(f, encoding='utf-8'))
        if j.get('schema') != 'jiayan-bench-reference/2':
            bad.append('%s: schema=%r' % (st, j.get('schema')))
        if j.get('opt_state') != st:
            bad.append('%s: opt_state=%r' % (st, j.get('opt_state')))
        ns = j.get('n_samples')
        if not ns or ns < a.min_n:
            bad.append('%s: n_samples=%r < %d' % (st, ns, a.min_n))
        if not j.get('eligible_for_external'):
            bad.append('%s: eligible_for_external=False' % st)
        bs = j.get('B3_suite_runtime_ms')
        if not bs or not isinstance(bs.get('programs'), dict) or not bs.get('programs'):
            bad.append('%s: 缺 B3_suite_runtime_ms（换尺 v2 未生效 — 须用 --repeat>=10 重新生成 reference）' % st)
            continue
        progs = bs['programs']
        if len(progs) < MIN_PROGRAMS:
            bad.append('%s: suite 程序数=%d < %d' % (st, len(progs), MIN_PROGRAMS))
        names = tuple(sorted(progs.keys()))
        if suite_names is None:
            suite_names = names
        elif names != suite_names:
            bad.append('%s: suite 程序集合不一致 %r != %r' % (st, names, suite_names))
        if bs.get('all_equal') is not True:
            bad.append('%s: B3_suite_runtime_ms.all_equal != True' % st)
        if j.get('B5_correctness', {}).get('result_equal') is not True:
            bad.append('%s: B5 result_equal != True' % st)
        rows = {}
        for pn, pb in progs.items():
            q = pb.get('runs', {}).get('qcc', {})
            stats = q.get('stats', {})
            med = stats.get('median')
            if med is None:
                bad.append('%s/%s: qcc median 缺失' % (st, pn))
                continue
            if q.get('rc') != 0 or not str(q.get('stdout_head', '')).strip():
                bad.append('%s/%s: qcc 输出异常 rc=%r out=%r' % (st, pn, q.get('rc'), q.get('stdout_head')))
            if pb.get('result_equal') is not True:
                bad.append('%s/%s: result_equal != True' % (st, pn))
            rows[pn] = {'median': med, 'ci95': stats.get('ci95'),
                        'samples': stats.get('samples') or [med], 'file': os.path.basename(f)}
        ok_rows[st] = rows

    if bad:
        print('[RED] Gate 6 bench 换尺判据:')
        for b in bad:
            print('  - ' + b)
        return 1

    print('GATE6_BENCH sha=%s n>=%d programs=%d' % (sha, a.min_n, len(suite_names)))
    sig, zero, slow = 0, 0, 0
    for pn in suite_names:
        off = ok_rows['off'][pn]
        peep = ok_rows['peep'][pn]
        full = ok_rows['optfull'][pn]
        d1, lo1, hi1 = boot_diff_ci(peep['samples'], off['samples'])
        d2, lo2, hi2 = boot_diff_ci(full['samples'], off['samples'])
        d3, lo3, hi3 = boot_diff_ci(full['samples'], peep['samples'])
        c1 = classify(d1, lo1, hi1)
        c2 = classify(d2, lo2, hi2)
        c3 = classify(d3, lo3, hi3)
        for c in (c1, c2):
            if c == '显著慢':
                slow += 1
            elif c == '显著收益':
                sig += 1
            else:
                zero += 1
        print('%-11s off=%7.2f  peep=%7.2f Δ=%+7.2f CI=[%+7.2f,%+7.2f] %-4s | optfull=%7.2f Δ=%+7.2f CI=[%+7.2f,%+7.2f] %-4s | full-peep Δ=%+7.2f %s'
              % (pn, off['median'], peep['median'], d1, lo1, hi1, c1,
                 full['median'], d2, lo2, hi2, c2, d3, c3))
    print('CI 汇总: 显著收益=%d 记0=%d 显著慢=%d（Δ 落进 95%%CI 记 0，不算收益；判据集 PASS 只代表数据契约+正确性，不代表收益）'
          % (sig, zero, slow))
    if slow > 0:
        print('[WARN] 显著慢 %d 项：见上表（ceiling=off；请登记台账/待修；本判据不阻断 CI）' % slow)
    if bad:
        print('[RED] Gate 6 bench 换尺判据:')
        for b in bad:
            print('  - ' + b)
        return 1
    print('== Gate 6 bench 换尺判据: PASS（suite>=%d 程序 × 三态 × n>=%d；median[95%%CI] 与 Δ[95%%CI] 已逐程序报告；显著慢 %d 项）=='
          % (MIN_PROGRAMS, a.min_n, slow))
    return 0


if __name__ == '__main__':
    sys.exit(main())
