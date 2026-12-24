#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Differential oracle: random C programs compiled by Jiayan (qcc) and gcc -O0.

Each generated program uses only well-defined integer arithmetic / control flow /
bitwise operations / arrays / structs and prints a deterministic result line.
Pass criterion: stdout + exit code identical for every case (N=500 -> 0 diffs).

Usage:
  python -X utf8 tools/diff_oracle.py --cc <compiler.exe> --n 500 --seed 20261219 \
      [--outdir DIR] [--keep] [--workers 2]
Exit: 0 iff all cases agree (and no compile/run error on either side).
"""
import argparse
import concurrent.futures
import os
import random
import shutil
import subprocess
import sys
import tempfile
import time

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RT = os.path.join(ROOT, 'srclib', 'qcc_rt.c')


def gen_program(rng, idx):
    a = rng.randint(-9, 9)
    b = rng.randint(1, 9)
    c = rng.randint(1, 7)
    n = rng.randint(3, 12)
    sh = rng.randint(1, 4)
    op1 = rng.choice(['+', '-', '^', '|', '&'])
    op2 = rng.choice(['+', '-', '^', '|', '&'])
    cond = rng.choice(['& 1', '> 0', '< 0', '>= 5', '!= 3'])
    return f'''#include <stdio.h>
struct Pair {{ int a; int b; }};
static int mix(int x, int y, int z) {{
    x = (x {op1} y) & 1023;
    y = (y {op2} z) + 7;
    z = ((z << {sh}) ^ (x >> 1)) & 1023;
    if ((x {cond})) y = y + x; else y = y - z;
    return x + y + z;
}}
int main(void) {{
    int x = {a}, y = {b}, z = {c};
    int arr[8];
    struct Pair p;
    int i, sum = 0;
    for (i = 0; i < 8; i++) arr[i] = (x + i * 3) & 63;
    for (i = 0; i < {n}; i++) {{
        x = (x + i * y) & 1023;
        if ((x {cond})) y += arr[i & 7]; else y -= arr[(i + 1) & 7];
        z = ((z + x) ^ (y >> 1)) & 1023;
    }}
    p.a = x; p.b = y;
    p.a = (p.a + p.b) & 1023;
    for (i = 0; i < 8; i++) sum = (sum + arr[i] * (i + 1)) & 65535;
    printf("%d %d %d %d %d\\n", x, y, z, p.a, sum);
    return (x + y + z) & 7;
}}
'''


def run(cmd, env=None, timeout=30):
    try:
        p = subprocess.run(cmd, capture_output=True, env=env, timeout=timeout)
        return p.returncode, p.stdout.decode('utf-8', 'replace'), p.stderr.decode('utf-8', 'replace')
    except subprocess.TimeoutExpired:
        return -99, '', 'timeout'


def check_case(args):
    idx, src, cc, outdir, keep = args
    case_dir = os.path.join(outdir, f'case_{idx:04d}')
    os.makedirs(case_dir, exist_ok=True)
    cf = os.path.join(case_dir, 't.c')
    with open(cf, 'w', encoding='utf-8', newline='\n') as f:
        f.write(src)
    env = dict(os.environ)
    env['QCC_RT_PATH'] = RT
    for k in list(env):
        if k.startswith('QCC_DBG') or k in ('QCC_DUMP', 'QCC_CODEGEN'):
            env.pop(k)
    qexe = os.path.join(case_dir, 'q.exe')
    gexe = os.path.join(case_dir, 'g.exe')
    qcc_c, qcc_o, qcc_e = run([cc, cf, '-o', qexe], env=env)
    gcc_c, gcc_o, gcc_e = run(['gcc', '-O0', cf, '-o', gexe])
    res = {'idx': idx, 'ok': False, 'why': ''}
    if qcc_c != 0 or gcc_c != 0:
        res['why'] = f'cc q={qcc_c} g={gcc_c} qerr={qcc_e.strip()[:200]}'
    else:
        qrc, qout, qerr = run([qexe])
        grc, gout, gerr = run([gexe])
        # Windows 文本模式: msvcrt/gcc 把 \n 转成 \r\n，qcc 运行时直写 \n。
        # 比较前统一行尾（语义内容不变），避免平台换行差异造成 100% 假 DIFF。
        qn, gn = qout.replace('\r\n', '\n'), gout.replace('\r\n', '\n')
        if qrc == grc and qn == gn:
            res['ok'] = True
        else:
            res['why'] = f'run qrc={qrc} grc={grc} qout={qn.strip()!r} gout={gn.strip()!r}'
    if not keep:
        shutil.rmtree(case_dir, ignore_errors=True)
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', required=True)
    ap.add_argument('--n', type=int, default=500)
    ap.add_argument('--seed', type=int, default=20261219)
    ap.add_argument('--outdir', default='')
    ap.add_argument('--keep', action='store_true')
    ap.add_argument('--workers', type=int, default=2)
    a = ap.parse_args()
    outdir = a.outdir or tempfile.mkdtemp(prefix='diff_oracle_')
    os.makedirs(outdir, exist_ok=True)
    rng = random.Random(a.seed)
    jobs = []
    for i in range(a.n):
        src = gen_program(rng, i)
        jobs.append((i, src, a.cc, outdir, a.keep))
    t0 = time.time()
    diffs = []
    done = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, a.workers)) as ex:
        for r in ex.map(check_case, jobs):
            done += 1
            if not r['ok']:
                diffs.append(r)
                print(f"DIFF case {r['idx']}: {r['why']}")
            if done % 50 == 0:
                print(f"  [{done}/{a.n}] elapsed={time.time()-t0:.1f}s diffs={len(diffs)}")
    elapsed = time.time() - t0
    print(f"DIFF_ORACLE N={a.n} DIFF={len(diffs)} seed={a.seed} elapsed={elapsed:.1f}s outdir={outdir}")
    print('DIFF_ORACLE:', 'PASS' if not diffs else 'FAIL')
    return 0 if not diffs else 1


if __name__ == '__main__':
    sys.exit(main())
