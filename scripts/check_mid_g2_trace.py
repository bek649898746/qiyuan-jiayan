#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""check_mid_g2_trace —— G2 立红判据：`passes==分支数` + `QCC_MID_TRACE`（施工表 0-E）。

口径：
  * 调度分支数 B = 主源 `中端pass调度()` 里 `若 (中端允(N)) {` 分支 个数（今天 13）。
  * G2-1 真数：`-O2 -c` + QCC_IR_STATS=1 的 `[IR-STATS] mid` 行 `passes` 与 `run` 均 == B（全开）。
  * G2-2 关一 pass：`-O2 --no-mid-cse -c` 的 `passes` == B-1。
  * G2-3 `QCC_MID_TRACE=1`：stderr 出现 每分支 一行 `[MID-TRACE] <name>`（name ∈ 13 code），
          行数 == B；`--no-mid-cse` 时 行数 == B-1 且 无 cse 行；不设 env 时 无 `[MID-TRACE]`。
  （今天：QCC_MID_TRACE 无输出 ⟹ RED；`passes==分支数` 本身 今天 已 成立，但 trace 缺 仍 红。）

用法: python -X utf8 scripts/check_mid_g2_trace.py [--cc qcc_zh_seed.exe] [--src <主源>]
退出码: 0 = PASS / 1 = RED（今天 必 RED）/ 2 = 环境缺
"""
import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_SRC = os.path.join(REPO, 'srclib_jiayan', 'qcc_zh.jy')
RT = os.path.join(REPO, 'srclib', 'qcc_rt.c')
CODES = ['dce', 'cse', 'gvn', 'licm', 'rot', 'promo', 'magic', 'unroll', 'inline', 'cmov', 'argpass', 'devirt', 'aa']

PROBE = r'''#include <stdio.h>
struct S { int a; int b; };
int f(struct S *p, int n) {
    int i, s = 0;
    for (i = 0; i < n; i++) { s += p->a + p->a; }
    return s;
}
int main(void) { struct S s = {3, 4}; printf("%d\n", f(&s, 10)); return 0; }
'''


def sched_branches(src_lines):
    body = []
    for i, L in enumerate(src_lines):
        if re.search(r'中端pass调度\s*\(\s*空\s*\)', L):
            for j in range(i, min(i + 200, len(src_lines))):
                body.append(src_lines[j])
                if j > i and src_lines[j].strip() == '}':
                    break
            break
    txt = '\n'.join(body)
    br = re.findall(r'若\s*\(中端允\((\d+)\)\)\s*\{', txt)
    return len(br), br


def run(cc, args, env, tmo=180):
    r = subprocess.run([cc] + args, cwd=REPO, env=env, capture_output=True, timeout=tmo)
    return r.returncode, ((r.stderr or b'') + (r.stdout or b'')).decode('utf-8', 'replace')


def parse_stats(out):
    for L in out.splitlines():
        if '[IR-STATS] mid ' in L:
            m = re.search(r'passes=(\d+)\s+run=(\d+)', L)
            if m:
                return int(m.group(1)), int(m.group(2)), L
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(REPO, 'qcc_zh_seed.exe'))
    ap.add_argument('--src', default=DEFAULT_SRC)
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(REPO, a.cc)
    srcp = a.src if os.path.isabs(a.src) else os.path.join(REPO, a.src)
    if not os.path.exists(cc) or not os.path.exists(srcp):
        print('[环境] 缺 编译器/主源')
        return 2
    lines = open(srcp, encoding='utf-8-sig', errors='replace').read().splitlines()
    B, brs = sched_branches(lines)
    if B < 1:
        print('[环境] 找不到 中端pass调度 分支')
        return 2
    env = dict(os.environ)
    env['QCC_RT_PATH'] = RT
    for k in list(env):
        if k.startswith('QCC_DBG') or k in ('QCC_CODEGEN', 'QCC_DUMP', 'QCC_MID_OFF', 'QCC_IR_STATS', 'QCC_MID_TRACE'):
            env.pop(k, None)
    work = tempfile.mkdtemp(prefix='qcc_g2tr_')
    bad = []
    info = []
    try:
        src = os.path.join(work, 'probe.c')
        open(src, 'w', encoding='utf-8', newline='\n').write(PROBE)
        o = os.path.join(work, 'p.o')
        e_stats = dict(env)
        e_stats['QCC_IR_STATS'] = '1'
        rc, out = run(cc, ['-O2', '-c', src, '-o', o], e_stats)
        ps = parse_stats(out)
        if rc != 0 or ps is None:
            bad.append('G2-1 取不到 [IR-STATS] mid (rc=%d)' % rc)
        else:
            p, r, _ = ps
            info.append('G2-1 分支 B=%d; stats passes=%d run=%d' % (B, p, r))
            if p != B or r != B:
                bad.append('G2-1 passes/run (%d/%d) != 分支数 %d' % (p, r, B))
        rc, out = run(cc, ['-O2', '--no-mid-cse', '-c', src, '-o', o], e_stats)
        ps = parse_stats(out)
        if rc != 0 or ps is None:
            bad.append('G2-2 --no-mid-cse 取不到 stats (rc=%d)' % rc)
        else:
            p, r, _ = ps
            info.append('G2-2 --no-mid-cse passes=%d run=%d (期望 %d)' % (p, r, B - 1))
            if p != B - 1 or r != B - 1:
                bad.append('G2-2 --no-mid-cse passes/run (%d/%d) != %d' % (p, r, B - 1))
        # G2-3 QCC_MID_TRACE
        e_tr = dict(env)
        e_tr['QCC_MID_TRACE'] = '1'
        rc, out = run(cc, ['-O2', '-c', src, '-o', o], e_tr)
        tr = [L for L in out.splitlines() if '[MID-TRACE]' in L]
        present = set()
        for L in tr:
            for c in CODES:
                if re.search(r'\b%s\b' % c, L):
                    present.add(c)
        info.append('G2-3 QCC_MID_TRACE 行数=%d 命中 code=%d/%d' % (len(tr), len(present), len(CODES)))
        if len(tr) != B or len(present) != len(CODES):
            bad.append('G2-3 QCC_MID_TRACE 缺/不全 (行=%d 分支=%d code=%d/%d)' % (len(tr), B, len(present), len(CODES)))
        rc, out = run(cc, ['-O2', '--no-mid-cse', '-c', src, '-o', o], e_tr)
        tr2 = [L for L in out.splitlines() if '[MID-TRACE]' in L]
        if any(re.search(r'\bcse\b', L) for L in tr2) or len(tr2) != B - 1:
            bad.append('G2-3 --no-mid-cse trace 应 %d 行且无 cse (实 %d)' % (B - 1, len(tr2)))
        rc, out = run(cc, ['-O2', '-c', src, '-o', o], env)
        if '[MID-TRACE]' in out:
            bad.append('G2-3 未设 QCC_MID_TRACE 仍 输出 [MID-TRACE]')
    finally:
        shutil.rmtree(work, ignore_errors=True)
    for x in info:
        print('[info] ' + x)
    if bad:
        for b in bad:
            print('[FAIL] ' + b)
        print('== G2 passes/QCC_MID_TRACE 判据: RED (待 trace 落地) ==')
        return 1
    print('== G2 passes/QCC_MID_TRACE 判据: PASS ==')
    return 0


if __name__ == '__main__':
    sys.exit(main())
