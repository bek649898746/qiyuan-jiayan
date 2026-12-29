#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""mid_baseline.py — 中端二阶段量尺：-O0/-O1/-O2 档 × gcc -O0/-O1/-O2 的 bench 基线。

N5 (2026-12-28) 硬化：
  · `--suite core|ext|all` —— core 6（原基线，不改）与 ext 8（float_dot / switch_str /
    struct_copy / nested_loop / recursion / multi_tu / alias_writes / mem_ops；与 core 隔离）；
  · 每 bench 增记：`hit`（`QCC_IR_STATS=1 -O2` 的 `[IR-STATS] mid` 逐 pass hit/reject）、
    `compile_ms`（qcc 三档编译墙钟）、`exe_bytes`（qcc 三档产物大小）；
  · 基线 + 退化阈值：默认按 suite 读 `bench/mid_baseline[_ext]_baseline.json`；
    `qcc -O2` 或 `-O1` 实测 ms 相对基线 > +15%（`--thresh`）即 `regress` 判红（rc=1）；
    `--save-baseline <path>` 可写/刷新基线；`--no-baseline` 关闭对比；
  · 既有口径不变：6 个 exe 对 gcc -O0 基准 stdout 全等记 `eq_all`；同轮交替 min-of-N 计时；
    `QCC_DUMP=ir` 的 SSA 计数行原样记录。

用法:
  python -X utf8 scripts/mid_baseline.py [--cc qcc_zh_seed.exe] [--suite core|ext|all]
        [--n 10] [--warmup 2] [--thresh 0.15] [--baseline <json>] [--save-baseline <json>]
        [--no-baseline] [--json out.json]
退出码: 0 = eq_all 且无 >thresh 退化；1 = 退化或 eq 失败；2 = 缺件。
"""
import argparse
import hashlib
import io
import json
import math
import os
import re
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from qcc_codegen import ENV_VAR as _QCGEN  # 唯一真源

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GCC = r'C:\mingw-w64\bin\gcc.exe'
# core 6（原基线，不改）
CORE = {
    'loopsum': ['bench/loopsum.c'],
    'bitops': ['bench/bitops.c'],
    'frames': ['bench/frames.c'],
    'ptrchain': ['bench/ptrchain.c'],
    'bigbench': ['bench/bigbench.c'],
    'calls': ['bench/calls.c'],
}
# ext 8（N5；multi_tu 为双源）
EXT = {
    'float_dot': ['bench/float_dot.c'],
    'switch_str': ['bench/switch_str.c'],
    'struct_copy': ['bench/struct_copy.c'],
    'nested_loop': ['bench/nested_loop.c'],
    'recursion': ['bench/recursion.c'],
    'multi_tu': ['bench/multi_tu.c', 'bench/multi_tu_lib.c'],
    'alias_writes': ['bench/alias_writes.c'],
    'mem_ops': ['bench/mem_ops.c'],
}
BASELINE_CORE = 'bench/mid_baseline_baseline.json'
BASELINE_EXT = 'bench/mid_baseline_ext_baseline.json'
LEVELS = ['O0', 'O1', 'O2']
STRIP = (_QCGEN, 'QCC_TEST_BIN', 'QCC_DUMP', 'QCC_IR_STATS', 'QCC_MEM_REPORT',
         'QCC_DBG_TIME', 'QCC_OPT', 'QCC_IR_FOLD')
MID_RE = re.compile(r'\[IR-STATS\] mid opt=(\d+) off=(\d+) passes=(\d+) run=(\d+) hit=(\d+)(.*)$')


def clean_env():
    e = dict(os.environ)
    for k in STRIP:
        e.pop(k, None)
    return e


def sha8(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()[:8]


def norm(b):
    return b.replace(b'\r\n', b'\n').replace(b'\r', b'\n')


def run_out(cmd, env, timeout=120):
    r = subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True, timeout=timeout)
    return r.returncode, norm(r.stdout or b''), norm(r.stderr or b'')


def run_time(cmd, env, timeout=120):
    t0 = time.perf_counter()
    r = subprocess.run(cmd, cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=timeout)
    return r.returncode, (time.perf_counter() - t0) * 1000.0


def ssa_counts(cc, env):
    probe = os.path.join(ROOT, 'scripts', 'probe', 'kw3_funcs.c')
    if not os.path.exists(probe):
        return {'error': 'probe missing'}
    e = dict(env)
    e['QCC_DUMP'] = 'ir'
    tmp = tempfile.mkdtemp(prefix='_midssa_')
    rc, so, se = run_out([cc, '-c', probe, '-o', os.path.join(tmp, 'kw3.obj')], e, timeout=300)
    line = ''
    for l in (so + b'\n' + se).decode('utf-8', 'replace').splitlines():
        if l.strip().startswith('-- IR SSA'):
            line = l.strip()
    return {'rc': rc, 'line': line}


def parse_mid(stderr_text):
    """解析 `[IR-STATS] mid opt=.. off=.. passes=.. run=.. hit=.. dce=H/R rot=H/R gvn=H/R licm=H/R promo=H/R magic=H/R unroll=H/R inline=H/R`。"""
    out = {}
    for l in stderr_text.splitlines():
        m = MID_RE.search(l)
        if not m:
            continue
        d = {'opt': int(m.group(1)), 'off': int(m.group(2)), 'passes': int(m.group(3)),
             'run': int(m.group(4)), 'hit': int(m.group(5))}
        for p in ('dce', 'rot', 'gvn', 'licm', 'promo', 'magic', 'unroll', 'inline', 'cse', 'cmov', 'argpass', 'devirt', 'aa'):
            mm = re.search(p + r'=(\d+)/(\d+)', m.group(6))
            if mm:
                d[p] = {'hit': int(mm.group(1)), 'rej': int(mm.group(2))}
        out['mid'] = d
        break
    return out


def compile_hit(cc, srcs, env, lv):
    """单独编译一次（带 QCC_IR_STATS=1）抓 [IR-STATS] mid 行 → 逐 pass hit/reject。"""
    e = dict(env)
    e['QCC_IR_STATS'] = '1'
    tmp = tempfile.mkdtemp(prefix='_midhit_')
    x = os.path.join(tmp, 'h.exe')
    r = subprocess.run([cc, '-' + lv] + srcs + ['-o', x], cwd=ROOT, env=e, capture_output=True, timeout=300)
    txt = ((r.stdout or b'') + (r.stderr or b'')).decode('utf-8', 'replace')
    return parse_mid(txt)


def load_baseline(suite):
    """返回 {bench: {qO0..gO2}}（按 suite 读取对应基线文件；缺失/坏 → {}）。"""
    files = []
    if suite in ('core', 'all'):
        files.append(BASELINE_CORE)
    if suite in ('ext', 'all'):
        files.append(BASELINE_EXT)
    out = {}
    src = []
    for f in files:
        p = f if os.path.isabs(f) else os.path.join(ROOT, f)
        if not os.path.exists(p):
            continue
        try:
            d = json.load(io.open(p, encoding='utf-8'))
        except Exception:
            continue
        benches = d.get('benches', d)
        for b, v in benches.items():
            ms = v.get('ms', v) if isinstance(v, dict) else None
            if isinstance(ms, dict):
                out[b] = dict(ms)
                src.append('%s:%s' % (os.path.basename(p), b))
    return out, src


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default='qcc_zh_seed.exe')
    ap.add_argument('--suite', choices=['core', 'ext', 'all'], default='core')
    ap.add_argument('--n', type=int, default=10)
    ap.add_argument('--warmup', type=int, default=2)
    ap.add_argument('--outer', type=int, default=1, help='P0-BUD-4: 外层次数 (每层 n 轮取 min; 记录 各层 min 的 min/max)')
    ap.add_argument('--thresh', type=float, default=0.15, help='退化阈值（>15%% 判红）')
    ap.add_argument('--baseline', default='', help='基线 json（默认按 suite 取 bench/mid_baseline[_ext]_baseline.json）')
    ap.add_argument('--save-baseline', default='', help='把本次测量写入基线 json')
    ap.add_argument('--no-baseline', action='store_true')
    ap.add_argument('--json', default='')
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(ROOT, a.cc)
    if not os.path.exists(cc):
        print('FAIL: cc not found: %s' % cc); sys.exit(2)
    if not os.path.exists(GCC):
        print('FAIL: gcc not found: %s' % GCC); sys.exit(2)
    env = clean_env()
    tmp = tempfile.mkdtemp(prefix='_midbase_')
    if a.suite == 'core':
        benches = list(CORE.keys())
        table = CORE
    elif a.suite == 'ext':
        benches = list(EXT.keys())
        table = EXT
    else:
        benches = list(CORE.keys()) + list(EXT.keys())
        table = dict(CORE); table.update(EXT)
    res = {'cc': os.path.basename(cc), 'cc_sha8': sha8(cc), 'suite': a.suite, 'n': a.n, 'warmup': a.warmup, 'outer': a.outer,
           'gcc_flags': ['-march=znver3'], 'time': time.strftime('%Y-%m-%d %H:%M:%S'),
           'benches': {}, 'eq_all': True, 'exec_sha8': {}, 'ssa': None,
           'thresh': a.thresh, 'baseline': [], 'regress': []}

    for b in benches:
        srcs = table[b]
        exes = {}
        compile_ms = {}
        for lv in LEVELS:
            qx = os.path.join(tmp, '%s_q%s.exe' % (b, lv))
            gx = os.path.join(tmp, '%s_g%s.exe' % (b, lv))
            t0 = time.perf_counter()
            rq = subprocess.run([cc, '-' + lv] + srcs + ['-o', qx], cwd=ROOT, env=env, capture_output=True, timeout=300)
            compile_ms['q' + lv] = round((time.perf_counter() - t0) * 1000.0, 1)
            if rq.returncode != 0 or not os.path.exists(qx):
                print('FAIL: qcc -%s compile %s rc=%s %s' % (lv, b, rq.returncode, rq.stderr[:200])); sys.exit(1)
            rg = subprocess.run([GCC, '-' + lv, '-march=znver3'] + srcs + ['-o', gx], cwd=ROOT, env=env, capture_output=True, timeout=300)
            if rg.returncode != 0 or not os.path.exists(gx):
                print('FAIL: gcc -%s compile %s rc=%s' % (lv, b, rg.returncode)); sys.exit(1)
            exes['q' + lv] = qx
            exes['g' + lv] = gx
        outs = {}
        for k, exe in exes.items():
            rc, so, _ = run_out([exe], env)
            outs[k] = (rc, so)
        base = outs['gO0']
        eq = all(v == base for v in outs.values())
        if not eq:
            res['eq_all'] = False
        sh = {k: sha8(exes['q' + k]) for k in LEVELS}
        res['exec_sha8'][b] = sh
        exe_bytes = {k: os.path.getsize(exes['q' + k]) for k in LEVELS}
        hit = compile_hit(cc, srcs, env, 'O2')
        hit1 = compile_hit(cc, srcs, env, 'O1')
        times = {k: [] for k in exes}
        outer_mins = {k: [] for k in exes}
        keys = list(exes.keys())
        for w in range(a.warmup):
            for k in keys:
                run_time([exes[k]], env)
        for oo in range(max(1, a.outer)):
            ot = {k: [] for k in exes}
            for r in range(a.n):
                order = keys[-r % len(keys):] + keys[:-r % len(keys)] if r % len(keys) else keys
                for k in order:
                    rc, dt = run_time([exes[k]], env)
                    times[k].append(dt); ot[k].append(dt)
            for k in keys:
                outer_mins[k].append(min(ot[k]))
        m = {k: min(v) for k, v in times.items()}
        ratios = {
            'q0_g0': m['qO0'] / m['gO0'],
            'q1_g1': m['qO1'] / m['gO1'],
            'q2_g2': m['qO2'] / m['gO2'],
            'q2_g0': m['qO2'] / m['gO0'],
            'q2_g1': m['qO2'] / m['gO1'],
            'q1_g0': m['qO1'] / m['gO0'],
        }
        res['benches'][b] = {
            'eq': eq,
            'ms': {k: round(m[k], 2) for k in m},
            'ms_max': {k: round(max(times[k]), 2) for k in times},
            'ms_outer_min': {k: round(min(outer_mins[k]), 2) for k in outer_mins},
            'ms_outer_max': {k: round(max(outer_mins[k]), 2) for k in outer_mins},
            'ratio': {k: round(v, 3) for k, v in ratios.items()},
            'q_sha8': sh,
            'o1_eq_o2': (sh['O1'] == sh['O2']),
            'o0_eq_o1': (sh['O0'] == sh['O1']),
            'compile_ms': compile_ms,
            'exe_bytes': exe_bytes,
            'hit': hit,
            'hit_o1': hit1,
            'mid': hit.get('mid'),
            'mid_o1': hit1.get('mid'),
        }
        hs = ''
        if 'mid' in hit:
            h = hit['mid']
            hs = ' | hit=%d dce=%d/%d rot=%d/%d gvn=%d/%d licm=%d/%d promo=%d/%d magic=%d/%d unroll=%d/%d inline=%d/%d' % (
                h['hit'], h.get('dce', {}).get('hit', 0), h.get('dce', {}).get('rej', 0),
                h.get('rot', {}).get('hit', 0), h.get('rot', {}).get('rej', 0),
                h.get('gvn', {}).get('hit', 0), h.get('gvn', {}).get('rej', 0),
                h.get('licm', {}).get('hit', 0), h.get('licm', {}).get('rej', 0),
                h.get('promo', {}).get('hit', 0), h.get('promo', {}).get('rej', 0),
                h.get('magic', {}).get('hit', 0), h.get('magic', {}).get('rej', 0),
                h.get('unroll', {}).get('hit', 0), h.get('unroll', {}).get('rej', 0),
                h.get('inline', {}).get('hit', 0), h.get('inline', {}).get('rej', 0))
            hs += ' cse=%d/%d cmov=%d/%d argpass=%d/%d devirt=%d/%d aa=%d/%d' % (
                h.get('cse', {}).get('hit', 0), h.get('cse', {}).get('rej', 0),
                h.get('cmov', {}).get('hit', 0), h.get('cmov', {}).get('rej', 0),
                h.get('argpass', {}).get('hit', 0), h.get('argpass', {}).get('rej', 0),
                h.get('devirt', {}).get('hit', 0), h.get('devirt', {}).get('rej', 0),
                h.get('aa', {}).get('hit', 0), h.get('aa', {}).get('rej', 0))
        print('  %-12s eq=%s | q=%5.1f/%5.1f/%5.1f  g=%5.1f/%5.1f/%5.1f | q2/g0=%.2f q2/g1=%.2f q2/g2=%.2f q1/g0=%.2f | sz(q2)=%dB%s'
              % (b, eq, m['qO0'], m['qO1'], m['qO2'], m['gO0'], m['gO1'], m['gO2'],
                 ratios['q2_g0'], ratios['q2_g1'], ratios['q2_g2'], ratios['q1_g0'], exe_bytes['O2'], hs), flush=True)

    # 基线对比（退化阈值）
    base_ms = {}
    if not a.no_baseline:
        if a.baseline:
            p = a.baseline if os.path.isabs(a.baseline) else os.path.join(ROOT, a.baseline)
            if os.path.exists(p):
                d = json.load(io.open(p, encoding='utf-8'))
                for b, v in d.get('benches', d).items():
                    if isinstance(v, dict) and isinstance(v.get('ms', v), dict):
                        base_ms[b] = dict(v.get('ms', v))
                res['baseline'] = [os.path.basename(p)]
        else:
            base_ms, src = load_baseline(a.suite)
            res['baseline'] = src
    for b in benches:
        if b in base_ms:
            cur = res['benches'][b]['ms']
            bb = base_ms[b]
            for lv in ('qO1', 'qO2'):
                if lv in bb and bb[lv] > 0 and cur[lv] > bb[lv] * (1.0 + a.thresh):
                    res['regress'].append('%s %s: %.1fms > base %.1fms x %.2f' % (b, lv, cur[lv], bb[lv], 1.0 + a.thresh))

    geo = {}
    for rk in ('q0_g0', 'q1_g1', 'q2_g2', 'q2_g0', 'q2_g1', 'q1_g0'):
        vals = [res['benches'][b]['ratio'][rk] for b in benches]
        geo[rk] = round(math.exp(sum(math.log(v) for v in vals) / len(vals)), 3)
    res['geo'] = geo
    res['ssa'] = ssa_counts(cc, env)
    ok = res['eq_all'] and not res['regress']
    print('-' * 100)
    print('  suite=%s geo: %s' % (a.suite, ' '.join('%s=%.3f' % (k, v) for k, v in geo.items())))
    print('  eq_all=%s regress=%s ssa=%s' % (res['eq_all'], res['regress'], res['ssa'].get('line', '')[:100]))
    if a.save_baseline:
        sp = a.save_baseline if os.path.isabs(a.save_baseline) else os.path.join(ROOT, a.save_baseline)
        bd = {'suite': a.suite, 'cc_sha8': res['cc_sha8'], 'time': res['time'],
              'thresh': a.thresh, 'benches': {b: {'ms': res['benches'][b]['ms'], 'ratio': res['benches'][b]['ratio']} for b in benches}}
        io.open(sp, 'w', encoding='utf-8').write(json.dumps(bd, ensure_ascii=False, indent=1))
        print('  baseline saved:', sp)
    if a.json:
        io.open(a.json, 'w', encoding='utf-8').write(json.dumps(res, ensure_ascii=False, indent=1))
    sys.exit(0 if ok else 1)


if __name__ == '__main__':
    main()
