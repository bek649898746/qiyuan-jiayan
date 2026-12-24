# -*- coding: utf-8 -*-
"""check_bench_contract.py — G2.2 bench reference 契约闸（2026-12-20 · 虾米）

校验 bench/reference_<qccsha8>_<opt态>_<gccver>_<n>.json：
  - 命名与内容一致（sha/opt_state/gcc tag）；同 (sha8,opt) 的 n 从 1 连续不重复（永不覆盖）
  - 必需字段：opt_state / cc_sha256 / n_samples / argv / clock / eligible_for_external / B1..B5
  - B1 同时含 t0(外部墙钟) 与 t1(QCC_DBG_TIME 内部合计)
  - B2 stages = 四阶段（词法+宏展开/解析/码生成/对象写）
  - B3 含 gcc_O0/gcc_O2/gcc_Os + result_equal
  - eligible_for_external == (n_samples >= 10)  ⟹ samples<10 不得标对外可引用
另含 --selftest：篡改 n_samples<10 但 eligible=True 必须红。
"""
import argparse
import io
import json
import os
import re
import sys

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
BENCH = os.path.join(ROOT, 'bench')
NAME_RE = re.compile(r'^reference_([0-9A-Fa-f]{8})_(off|peep|optfull)_(gcc[0-9A-Za-z._-]+)_(\d+)\.json$')
PHASES = ('词法+宏展开', '解析', '码生成', '对象写')
REQ_TOP = ('opt_state', 'cc_sha256', 'n_samples', 'argv', 'clock',
           'eligible_for_external', 'B1_compile_speed_ms', 'B2_compile_phases_ms',
           'B3_runtime_ms', 'B4_hello_bytes', 'B5_correctness')


def check_obj(name, obj):
    errs = []
    m = NAME_RE.match(name)
    if not m:
        return ['bad filename: %s' % name]
    sha8, opt, gcc_tag, n = m.group(1).upper(), m.group(2), m.group(3), int(m.group(4))
    if n < 1:
        errs.append('%s: n must be >=1' % name)
    for k in REQ_TOP:
        if k not in obj:
            errs.append('%s: missing field %s' % (name, k))
    if errs:
        return errs
    if obj['opt_state'] != opt:
        errs.append('%s: opt_state=%r != filename %r' % (name, obj['opt_state'], opt))
    if str(obj.get('cc_sha8', '')).upper() != sha8:
        errs.append('%s: cc_sha8=%r != filename %r' % (name, obj.get('cc_sha8'), sha8))
    if not re.match(r'^[0-9a-f]{64}$', str(obj.get('cc_sha256', ''))):
        errs.append('%s: cc_sha256 not 64 hex' % name)
    ns = obj.get('n_samples')
    if not isinstance(ns, int) or ns < 1:
        errs.append('%s: n_samples invalid %r' % (name, ns))
    elif obj.get('eligible_for_external') != (ns >= 10):
        errs.append('%s: eligible_for_external=%r violates samples>=10 rule (n_samples=%d)'
                    % (name, obj.get('eligible_for_external'), ns))
    if not isinstance(obj.get('argv'), list) or not obj.get('argv'):
        errs.append('%s: argv missing/empty' % name)
    if not isinstance(obj.get('clock'), dict) or 'started' not in obj['clock']:
        errs.append('%s: clock missing started' % name)
    # B1 t0/t1
    for src in ('hello', 'min'):
        row = obj['B1_compile_speed_ms'].get('sources', {}).get(src, {})
        if 'qcc' not in row:
            errs.append('%s: B1 %s qcc t0 missing' % (name, src))
        if 'qcc_t1' not in row or not row.get('qcc_t1'):
            errs.append('%s: B1 %s qcc t1 (QCC_DBG_TIME) missing' % (name, src))
        for fl in ('gcc_O0', 'gcc_O2', 'gcc_Os'):
            if fl not in row:
                errs.append('%s: B1 %s %s missing' % (name, src, fl))
    # B2 phases
    for src in ('hello', 'min'):
        ph = obj['B2_compile_phases_ms'].get('sources', {}).get(src, {}).get('phases', {})
        for p in PHASES:
            if p not in ph:
                errs.append('%s: B2 %s phase %s missing' % (name, src, p))
    # B3
    b3 = obj['B3_runtime_ms']
    for k in ('qcc', 'gcc_O0', 'gcc_O2', 'gcc_Os'):
        if k not in b3.get('runs', {}):
            errs.append('%s: B3 run %s missing' % (name, k))
    if 'result_equal' not in b3:
        errs.append('%s: B3 result_equal missing' % name)
    # B3 suite（换尺 v2：>=5 程序；旧 reference 无此字段则跳过，新生成的必须自洽）
    bs = obj.get('B3_suite_runtime_ms')
    if bs is not None:
        progs = bs.get('programs') if isinstance(bs, dict) else None
        if not isinstance(progs, dict) or not progs:
            errs.append('%s: B3_suite_runtime_ms.programs missing/empty' % name)
        else:
            for pn, pb in progs.items():
                for k in ('qcc', 'gcc_O0', 'gcc_O2', 'gcc_Os'):
                    if k not in pb.get('runs', {}):
                        errs.append('%s: B3 suite %s missing run %s' % (name, pn, k))
                if 'result_equal' not in pb:
                    errs.append('%s: B3 suite %s result_equal missing' % (name, pn))
            if 'all_equal' not in bs:
                errs.append('%s: B3_suite_runtime_ms.all_equal missing' % name)
    # B4
    for k in ('qcc', 'gcc_O0'):
        if k not in obj['B4_hello_bytes']:
            errs.append('%s: B4 %s missing' % (name, k))
    return errs


def selftest():
    files = [f for f in sorted(os.listdir(BENCH)) if NAME_RE.match(f)]
    errs = []
    if not files:
        return ['selftest: no reference files to tamper']
    obj = json.load(io.open(os.path.join(BENCH, files[0]), encoding='utf-8'))
    obj['n_samples'] = 5
    obj['eligible_for_external'] = True
    e = check_obj(files[0], obj)
    if not any('eligible_for_external' in x for x in e):
        errs.append('selftest: n_samples<10 + eligible=True did not go red')
    obj2 = json.load(io.open(os.path.join(BENCH, files[0]), encoding='utf-8'))
    obj2['opt_state'] = 'optfull' if obj2['opt_state'] != 'optfull' else 'off'
    e2 = check_obj(files[0], obj2)
    if not any('opt_state' in x for x in e2):
        errs.append('selftest: opt_state mismatch did not go red')
    return errs


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--selftest', action='store_true')
    a = ap.parse_args(argv)
    if a.selftest:
        e = selftest()
        if e:
            print('BENCH_CONTRACT SELFTEST FAIL:', e)
            return 1
        print('BENCH_CONTRACT SELFTEST PASS (samples<10 eligible / opt_state mismatch go red)')
        return 0
    files = sorted(f for f in os.listdir(BENCH) if f.startswith('reference_') and f.endswith('.json'))
    if not files:
        print('BENCH_CONTRACT FAIL: no bench/reference_*.json')
        return 1
    errs = []
    seen = {}
    for f in files:
        try:
            obj = json.load(io.open(os.path.join(BENCH, f), encoding='utf-8'))
        except Exception as ex:
            errs.append('%s: JSON load error %s' % (f, ex))
            continue
        errs.extend(check_obj(f, obj))
        m = NAME_RE.match(f)
        if m:
            key = (m.group(1).upper(), m.group(2), m.group(3))
            seen.setdefault(key, []).append(int(m.group(4)))
    for key, ns in seen.items():
        if sorted(ns) != list(range(1, len(ns) + 1)):
            errs.append('non-contiguous/duplicate n for %r: %r' % (key, sorted(ns)))
    if errs:
        print('BENCH_CONTRACT FAIL: %d' % len(errs))
        for x in errs[:30]:
            print('  - ' + x)
        return 1
    print('BENCH_CONTRACT PASS files=%d (%s)' % (len(files), ', '.join(files)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
