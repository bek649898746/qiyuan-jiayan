#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""orphan_classes_gate —— G1.5 孤儿 check 三分类清单一致性闸（fast，不执行判据）。

检查：
  1. 按「ci.yml 递归引用可达」口径重算孤儿 check 集合（git 跟踪 scripts/check_*.py − 可达）；
     `scripts/orphan_check_classes.tsv` 必须恰好覆盖该集合（无漏、无多、无重复）。
  2. 每行 class ∈ {wire, old_gen, oneshot}，reason 非空；wire 的 probe_rc 必须 == 0 且 timeout_s > 0。
  3. `check_neg_anchors.py` 超时预算在 `run_orphan_checks.TIMEOUT_BUDGET` 中 ≥ 1800s（实测 >120s）。

用法: python -X utf8 scripts/orphan_classes_gate.py
退出码: 0 = PASS / 1 = FAIL
"""
import io
import os
import re
import subprocess
import sys

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TSV = os.path.join(REPO, 'scripts', 'orphan_check_classes.tsv')
PAT_FILE = re.compile(r'(?<![\w.-])((?:scripts[/\\])?[A-Za-z0-9_][A-Za-z0-9_.\-]*\.(?:py|ps1))')


def compute_orphan():
    r = subprocess.run(['git', 'ls-files', 'scripts/check_*.py'], cwd=REPO,
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    checks = sorted(x.strip() for x in (r.stdout or '').splitlines() if x.strip())

    def resolve(tok):
        tok = tok.replace('\\', '/')
        for c in (tok, 'scripts/' + tok):
            if os.path.exists(os.path.join(REPO, c)):
                return c
        return None

    seen = set()
    queue = ['.github/workflows/ci.yml']
    while queue:
        f = queue.pop()
        if f in seen:
            continue
        p = os.path.join(REPO, f)
        if not os.path.exists(p):
            continue
        seen.add(f)
        try:
            t = io.open(p, encoding='utf-8-sig', errors='replace').read()
        except Exception:
            continue
        for m in PAT_FILE.finditer(t):
            q = resolve(m.group(1))
            if q and q not in seen:
                queue.append(q)
    rnames = set(os.path.basename(x) for x in seen
                 if x.startswith('scripts/check_') and x.endswith('.py'))
    orph = [c for c in checks if os.path.basename(c) not in rnames]
    return checks, sorted(rnames), orph


def main():
    bad = []
    checks, reach, orph = compute_orphan()
    rows = []
    seen = set()
    for ln in io.open(TSV, encoding='utf-8').read().splitlines():
        if not ln.strip() or ln.startswith('#'):
            continue
        parts = ln.split('\t')
        if len(parts) < 6:
            bad.append('列数不足: %r' % ln[:100])
            continue
        rel, cls, why, prc, psec, ts = parts[:6]
        if rel in seen:
            bad.append('重复: %s' % rel)
        seen.add(rel)
        if cls not in ('wire', 'old_gen', 'oneshot'):
            bad.append('%s: 非法 class %r' % (rel, cls))
        if not why.strip():
            bad.append('%s: reason 为空' % rel)
        try:
            prc_i = int(float(prc)); ts_i = int(float(ts))
        except Exception:
            bad.append('%s: probe_rc/timeout 非数值' % rel); continue
        if cls == 'wire' and (prc_i != 0 or ts_i <= 0):
            bad.append('%s: wire 要求 probe_rc==0 且 timeout>0 (got %s/%s)' % (rel, prc_i, ts_i))
        if cls != 'wire' and ts_i != 0:
            bad.append('%s: 非 wire 的 timeout_s 应为 0' % rel)
    tsv_set = set(rel for rel in seen)
    orph_set = set(orph)
    miss = sorted(orph_set - tsv_set)
    extra = sorted(tsv_set - orph_set)
    if miss:
        bad.append('清单漏列 %d: %s' % (len(miss), miss[:8]))
    if extra:
        bad.append('清单多列 %d: %s' % (len(extra), extra[:8]))
    import run_orphan_checks as R
    if R.TIMEOUT_BUDGET.get('check_neg_anchors.py', 0) < 1800:
        bad.append('check_neg_anchors.py 超时预算不足 1800s: %r' % R.TIMEOUT_BUDGET.get('check_neg_anchors.py'))
    n_wire = sum(1 for ln in io.open(TSV, encoding='utf-8').read().splitlines()
                 if ln.strip() and not ln.startswith('#') and ln.split('\t')[1] == 'wire')
    print('orphan: tracked=%d ci_reachable=%d orphan=%d | tsv=%d wire=%d | timeout_budget check_neg_anchors=%ss'
          % (len(checks), len(reach), len(orph), len(tsv_set), n_wire, R.TIMEOUT_BUDGET.get('check_neg_anchors.py')))
    if bad:
        print('[FAIL] orphan 三分类闸:')
        for b in bad:
            print('   -', b)
        return 1
    print('ORPHAN_CLASSES_GATE PASS')
    return 0


if __name__ == '__main__':
    sys.exit(main())
