#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""check_o2_attribution_gate —— G0-3 O2 归因豁免表闭集闸（蓝图 2026-12-29 G0-3 · 虾米 2026-12-29）。

断言（可机判）：
  (a) TSV 3 列；类别 ∈ {parity, level}；脚本名存在；无重复；
  (b) 黑名单永不进表：check_gcc_oracle.py / check_csmith_oracle.py / check_mid_o2_oracle.py /
      check_elf_bench.py / check_elf_* / check_mid_corpus.py / run_anchors* / check_ir_bootstrap.py；
  (c) level 条目 reason 必须含 "O1" 且 "PASS" 证据字样；
  (d) 条数 只减不增：len(rows) <= BASELINE_MAX（2026-12-29 实测 = 152；增加须审计签字改本常量）；
  (e) check_ir_fn_size.py 必须在 O2_SLOW（或表内）—— 消除 151 > 150 闭集缺口；
  (f) --json <run_ir_checks --qcc-flags=-O2 结果>: fail==0、timeout==0、所有 O2-NA 的 orig_status==FAIL、
      o2_na 集合 ⊆ 表名集合、len(rows) <= 该次非 PASS 数（fail+timeout+o2_na）；未收录 FAIL 仍判红。
  --self-test: 破坏性探针（黑名单 / level 缺 O1 PASS / 超基线 / TIMEOUT 冒充 O2-NA / 未收录 FAIL）必须判红。
退出码: 0 = PASS / 1 = RED
"""
import argparse
import io
import json
import os
import re
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TSV = os.path.join(REPO, 'scripts', 'o2_flags_attribution.tsv')
RUNNER = os.path.join(REPO, 'scripts', 'run_ir_checks.py')
BASELINE_MAX = 152
BLACKLIST_PREFIXES = ('check_elf_', 'run_anchors')
BLACKLIST_NAMES = {
    'check_gcc_oracle.py', 'check_csmith_oracle.py', 'check_mid_o2_oracle.py',
    'check_elf_bench.py', 'check_mid_corpus.py', 'check_ir_bootstrap.py',
}


def parse_tsv(path):
    rows = []
    bad = []
    seen = set()
    for ln, line in enumerate(io.open(path, encoding='utf-8', errors='replace').read().splitlines(), 1):
        if not line.strip() or line.startswith('#'):
            continue
        parts = line.split('\t')
        if len(parts) < 3:
            bad.append('(a) L%d 列数<3: %r' % (ln, line[:80]))
            continue
        name, cls, why = parts[0].strip(), parts[1].strip(), parts[2].strip()
        if cls not in ('parity', 'level'):
            bad.append('(a) L%d 非法类别 %r' % (ln, cls))
        if name in seen:
            bad.append('(a) L%d 重复条目 %s' % (ln, name))
        seen.add(name)
        if not os.path.exists(os.path.join(REPO, 'scripts', name)):
            bad.append('(a) L%d 脚本不存在: %s' % (ln, name))
        if name in BLACKLIST_NAMES or any(name.startswith(p) for p in BLACKLIST_PREFIXES):
            bad.append('(b) L%d 黑名单判据不得进豁免表: %s' % (ln, name))
        if cls == 'level' and not ('O1' in why and 'PASS' in why):
            bad.append('(c) L%d level 条目缺 O1 矩阵 PASS 证据: %s' % (ln, name))
        rows.append((name, cls, why))
    return rows, bad


def check_runner_has_fn_size():
    try:
        t = io.open(RUNNER, encoding='utf-8', errors='replace').read()
    except Exception:
        return False
    m = re.search(r'O2_SLOW\s*=\s*\{([^}]*)\}', t, re.S)
    return bool(m and 'check_ir_fn_size.py' in m.group(1))


def check_json(path, row_names):
    bad = []
    try:
        j = json.load(io.open(path, encoding='utf-8'))
    except Exception as e:
        return ['(f) json 解析失败: %s' % e]
    if j.get('fail', 1) != 0 or j.get('timeout', 1) != 0:
        bad.append('(f) runner json fail=%s timeout=%s（必须 0/0）' % (j.get('fail'), j.get('timeout')))
    o2na = list(j.get('o2_na') or [])
    for r in j.get('results', []):
        if r.get('status') == 'O2-NA':
            if r.get('orig_status') != 'FAIL':
                bad.append('(f) O2-NA 源状态非 FAIL: %s orig=%s' % (r.get('name'), r.get('orig_status')))
            if r.get('name') not in row_names:
                bad.append('(f) O2-NA 不在表内: %s' % r.get('name'))
            if r.get('name') in BLACKLIST_NAMES:
                bad.append('(f) 黑名单判据出现 O2-NA: %s' % r.get('name'))
    nonpass = int(j.get('fail', 0)) + int(j.get('timeout', 0)) + len(o2na)
    if len(row_names) > nonpass:
        bad.append('(f) 表条数 %d > 该次非PASS数 %d（只减不增）' % (len(row_names), nonpass))
    if set(o2na) - set(row_names):
        bad.append('(f) o2_na 未全在表内: %s' % sorted(set(o2na) - set(row_names))[:5])
    return bad


def run_selftest():
    fails = []
    base_rows, base_bad = parse_tsv(TSV)
    if base_bad:
        return ['基线 TSV 已红: %s' % base_bad[:3]]
    w = tempfile.mkdtemp(prefix='qcc_g0_3_')

    def must_red(tag, content, expect_sub):
        p = os.path.join(w, tag + '.tsv')
        io.open(p, 'w', encoding='utf-8', newline='\n').write(content)
        rows, bad = parse_tsv(p)
        if not any(expect_sub in b for b in bad):
            fails.append('self-test: %s 未判红（期望含 %s; got %s）' % (tag, expect_sub, bad[:2]))

    head = '# h\n'
    must_red('black', head + 'check_gcc_oracle.py\tparity\tx O1 矩阵 PASS\n', '黑名单')
    must_red('level', head + 'check_mid_dce.py\tlevel\t分档自比 无证据\n', 'level 条目缺 O1')
    must_red('badcls', head + 'check_mid_dce.py\tfoo\tx\n', '非法类别')
    # 超基线
    lines = [head]
    for i in range(BASELINE_MAX + 1):
        lines.append('check_x%03d.py\tparity\tx\n' % i)
    p = os.path.join(w, 'over.tsv')
    io.open(p, 'w', encoding='utf-8', newline='\n').write(''.join(lines))
    rows, bad = parse_tsv(p)
    if len(rows) <= BASELINE_MAX and not any('超基线' in b for b in bad):
        fails.append('self-test: 超基线未判红')
    # 假 json：TIMEOUT 冒充 O2-NA
    fj = os.path.join(w, 'bad.json')
    json.dump({'fail': 0, 'timeout': 0, 'o2_na': ['check_mid_dce.py'],
               'results': [{'name': 'check_mid_dce.py', 'status': 'O2-NA', 'orig_status': 'TIMEOUT'}]},
              io.open(fj, 'w', encoding='utf-8'))
    if not any('源状态非 FAIL' in b for b in check_json(fj, {r[0] for r in base_rows})):
        fails.append('self-test: TIMEOUT 冒充 O2-NA 未判红')
    # 未收录 FAIL（fail>0）
    fj2 = os.path.join(w, 'bad2.json')
    json.dump({'fail': 1, 'timeout': 0, 'o2_na': [], 'results': []}, io.open(fj2, 'w', encoding='utf-8'))
    if not any('fail=' in b for b in check_json(fj2, {r[0] for r in base_rows})):
        fails.append('self-test: 未收录 FAIL 未判红')
    return fails


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--tsv', default=TSV)
    ap.add_argument('--json', default='')
    ap.add_argument('--self-test', action='store_true')
    a = ap.parse_args()
    if a.self_test:
        f = run_selftest()
        if f:
            print('== O2 归因闭集闸 self-test: FAIL ==')
            for x in f:
                print('  -', x)
            return 1
        print('== O2 归因闭集闸 self-test: PASS ==')
        return 0
    rows, bad = parse_tsv(a.tsv)
    row_names = [r[0] for r in rows]
    if len(rows) > BASELINE_MAX:
        bad.append('(d) 超基线: 表条数 %d > BASELINE_MAX %d（只减不增；增加须审计签字改常量）' % (len(rows), BASELINE_MAX))
    if not check_runner_has_fn_size():
        bad.append('(e) check_ir_fn_size.py 既不在 O2_SLOW 也不在表（闭集缺口 151>150 未闭）')
    if a.json:
        bad.extend(check_json(a.json, set(row_names)))
    print('[info] O2 归因表: %d 条（parity=%d level=%d，基线上限 %d）' % (
        len(rows), sum(1 for r in rows if r[1] == 'parity'), sum(1 for r in rows if r[1] == 'level'), BASELINE_MAX))
    if bad:
        print('== O2 归因闭集闸: FAIL ==')
        for x in bad:
            print('  -', x)
        return 1
    print('== O2 归因闭集闸: PASS ==')
    return 0


if __name__ == '__main__':
    sys.exit(main())
