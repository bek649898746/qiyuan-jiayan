# -*- coding: utf-8 -*-
"""check_csmith_oracle.py — Csmith 薄壳差分 oracle（G2.3 / Gate 3.4 · 2026-12-20 · 虾米）

判据：N 个随机 C 程序，gcc -O0 与 qcc 的运行输出（stdout）+ rc 逐字节相同；差异 0 → exit 0。
生成器：内置确定性 Csmith 风格薄壳（csmith 可执行不在 PATH 时用；遵守 manual/UB豁免清单.md 无 UB 规则）。
N6 (2026-12-28) 生成器 v2（`--gen v2`，默认）：增 pointer/alias write（p/q 同数组重叠指针）、
  struct 成员/嵌套 struct/结构复制、switch、recursion（有界）、mixed width（char/short/int/long long/unsigned）、
  溢出边界（unsigned 回绕 + 0x7fffffff/0x80000000u 无 UB 边界）、double（有限、0.5 倍数无舍入歧义）。
  `--gen v1` 保留旧形态（可复现 20261220 基线）。
输出：--json 写 checksum 表（默认 _evidence/20261220_g23_oracle/csmith_shell_checksums.json）。
R4（2026-12-22）：默认基线已存在时**拒绝覆盖**（防 `--n 8/50` 冒烟把 n=500 基线删成小样本）；
冒烟请带 `--json no-write`（CI 同口径）或 `--json <其它路径>` 另存；确需刷新正式基线加 `--overwrite-baseline`。

用法:
  python -X utf8 scripts/check_csmith_oracle.py --cc qcc_zh_v1.exe --n 500 --seed 20261220 --jobs 3
  python -X utf8 scripts/check_csmith_oracle.py --cc qcc_zh_v1.exe --n 8 --jobs 1 --json no-write   # 冒烟（不写基线）
"""
import argparse
import concurrent.futures
import hashlib
import json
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
DEFAULT_JSON = os.path.join(ROOT, '_evidence', '20261220_g23_oracle', 'csmith_shell_checksums.json')
sys.path.insert(0, os.path.join(ROOT, 'scripts'))
from qcc_codegen import ENV_VAR as _QCGEN  # noqa: E402


def gen_program_v1(i, seed):
    """确定性生成一个无 UB 的 C 程序（Csmith 风格薄壳 v1）。返回 (src_text, meta)。"""
    r = random.Random((seed * 1000003) ^ (i * 7919 + 17))
    c0 = r.randint(1, 99)
    c1 = r.randint(1, 99)
    c2 = r.choice([1, 2, 3, 5, 7, 11])
    c3 = r.randint(0, 255)
    loops = r.randint(6, 10)
    op = r.choice(['+', '^', '|'])
    cond = r.choice(['(x & 1) == 0', '(x % 3) == 0', '(y & 2) != 0', 'x > y', '(k & 1) == 1'])
    branch_a = r.choice(['a[j] + st.a', 'u[j] & 255u', '(x * %d) & 1023' % c2])
    branch_b = r.choice(['st.b + st.c', 'a[j] ^ y', '(y + k) & 1023'])
    src = f'''#include <stdio.h>
struct S {{ int a; unsigned int b; short c; }};
int main(void) {{
    int a[8];
    unsigned int u[8];
    unsigned long long h = 1469598103934665603ULL;
    int x = {c0};
    int y = {c1};
    struct S st;
    st.a = x * 3 + 7;
    st.b = (unsigned int)(y + 11);
    st.c = (short)({c3} + 1);
    for (int i = 0; i < 8; i++) {{
        a[i] = (i * {c2} + x) & 1023;
        u[i] = (unsigned int)(i * 13 + y + 1);
    }}
    for (int k = 0; k < {loops}; k++) {{
        int j = k & 7;
        x = (x {op} a[j] + k + {c2}) & 1023;
        y = (x ^ (y >> 1) ^ (k * {c2})) & 1023;
        h ^= (unsigned long long)(x + y);
        h *= 1099511628211ULL;
        u[j] = u[j] + (unsigned int)x * 3u + (unsigned int)k + 1u;
        h ^= (unsigned long long)(u[j]);
        h *= 1099511628211ULL;
        if ({cond}) {{
            h ^= (unsigned long long)({branch_a});
        }} else {{
            h ^= (unsigned long long)({branch_b});
        }}
        h *= 1099511628211ULL;
        h ^= (unsigned long long)((x / {c2}) + (y % 5));
        h *= 1099511628211ULL;
    }}
    printf("%llu\\n", h);
    return 0;
}}
'''
    meta = {'id': i, 'seed': seed, 'op': op, 'cond': cond, 'loops': loops}
    return src, meta


def gen_program_v2(i, seed):
    """N6 (2026-12-28): v2 生成器 —— pointer/alias write、struct 成员/嵌套/复制、switch、recursion、
    mixed width（char/short/int/long long/unsigned）、溢出边界（unsigned 回绕 + 0x7fffffff/0x80000000u）、
    double（0.5 倍数，有限无 NaN，整数化 checksum）。无 UB（signed 运算全程在非负/掩码内；unsigned 回绕合法）。"""
    r = random.Random((seed * 1000003) ^ (i * 7919 + 17))
    c0 = r.randint(1, 99)
    c1 = r.randint(1, 99)
    m1 = r.choice([1, 2, 3, 5, 7, 11])
    m2 = r.randint(1, 15)
    csh = r.randint(0, 255)
    bigc = r.choice([0x7FFFFFFF, 0x80000000, 0xFFFFFFF0, 4294967295])
    loff = r.choice([1, 2, 3])
    loops = r.randint(8, 14)
    op = r.choice(['+', '^', '|'])
    lop = r.choice(['+', '^'])
    cond = r.choice(['(x & 1) == 0', '(x % 3) == 0', '(y & 2) != 0', 'x > y', '(k & 1) == 1', '(ux & 3u) >= 2u'])
    sw0 = r.choice(['0ULL', '7ULL', '13ULL', '(unsigned long long)(x & 7)'])
    ba = r.choice(['a[j] + st.a', 'u[j] & 255u', '(x * %d) & 1023' % m1, '(long long)sh[j] + uc[j]'])
    bb = r.choice(['st.b + st.c', 'a[j] ^ y', '(y + k) & 1023', '(long long)(la[j] & 255)'])
    src = '''#include <stdio.h>

struct P { int x; int y; };
struct S { int a; unsigned int b; short c; long long d; struct P p; };

static long long rec_sum(int n) {
    if (n <= 0) return 0;
    return (long long)(n & 7) + rec_sum(n - 1);
}

int main(void) {
    int a[16];
    unsigned int u[16];
    long long la[16];
    unsigned char uc[16];
    short sh[16];
    struct S st;
    struct S st2;
    int x = %(c0)d;
    int y = %(c1)d;
    unsigned int ux = 2166136261u;
    long long lx = %(m2)d;
    unsigned long long h = 1469598103934665603ULL;
    int *p = a;
    int *q = a + %(loff)d;
    int i, k;

    for (i = 0; i < 16; i++) {
        a[i] = (i * %(m1)d + x) & 1023;
        u[i] = (unsigned int)(i * 13 + y + 1);
        la[i] = (long long)(i * %(m2)d + x) - 17;
        uc[i] = (unsigned char)((i * 7 + x) & 127);
        sh[i] = (short)((i * 5 + y) & 1023);
    }
    st.a = x * 3 + 7;
    st.b = (unsigned int)(y + 11);
    st.c = (short)(%(csh)d + 1);
    st.d = (long long)st.a * 5LL - 3LL;
    st.p.x = x + 1;
    st.p.y = y + 2;
    st2 = st;

    for (k = 0; k < %(loops)d; k++) {
        int j = k & 7;
        x = (x %(op)s a[j] + k + %(m1)d) & 1023;
        y = (x ^ (y >> 1) ^ (k * %(m2)d)) & 1023;
        h ^= (unsigned long long)(x + y);
        h *= 1099511628211ULL;
        ux = ux + (unsigned int)x * 3u + %(bigc)du;
        u[j] = u[j] + ux;
        h ^= (unsigned long long)ux;
        h *= 1099511628211ULL;
        lx = lx %(lop)s (long long)(u[j] & 255u) + (long long)k;
        lx = lx & 0xFFFFFFFFFFLL;
        h ^= (unsigned long long)lx;
        h *= 1099511628211ULL;
        sh[j] = (short)((sh[j] + (short)(k & 15)) & 1023);
        uc[j] = (unsigned char)((uc[j] + (unsigned char)(k & 7)) & 127u);
        h ^= (unsigned long long)(sh[j] + uc[j]);
        h *= 1099511628211ULL;
        p[j] = p[j] + 1;
        h ^= (unsigned long long)(unsigned int)q[j];
        h *= 1099511628211ULL;
        p[(j + %(loff)d) & 7] = (p[(j + %(loff)d) & 7] ^ (k & 7));
        h ^= (unsigned long long)(unsigned int)p[(j + %(loff)d) & 7];
        h *= 1099511628211ULL;
        st.a += st2.a & 7;
        st.b = st.b + (unsigned int)(k & 3);
        st.d += (long long)(st.p.y & 3);
        h ^= (unsigned long long)((long long)st.a + (long long)st.b + (long long)st.c + st.d + (long long)st.p.x + (long long)st.p.y);
        h *= 1099511628211ULL;
        switch (k & 3) {
        case 0: h ^= %(sw0)s; break;
        case 1: h ^= (unsigned long long)(j + 1); break;
        case 2: h ^= (unsigned long long)((x & 15) + 7); break;
        default: h ^= (unsigned long long)(y & 31); break;
        }
        h *= 1099511628211ULL;
        if ((k & 7) == 0) {
            h ^= (unsigned long long)rec_sum(k & 7);
            h *= 1099511628211ULL;
        }
        {
            double dv = 1.0 + (double)(k & 3) * 0.5;
            double ds = dv * (double)((x & 7) + 1);
            h ^= (unsigned long long)(long long)(ds * 4.0);
            h *= 1099511628211ULL;
        }
        if (%(cond)s) {
            h ^= (unsigned long long)(%(ba)s);
        } else {
            h ^= (unsigned long long)(%(bb)s);
        }
        h *= 1099511628211ULL;
    }
    printf("%%llu\\n", h);
    return 0;
}
''' % locals()
    meta = {'id': i, 'seed': seed, 'gen': 'v2', 'op': op, 'cond': cond, 'loops': loops}
    return src, meta


def gen_program(i, seed, gen='v2'):
    if gen == 'v1':
        return gen_program_v1(i, seed)
    return gen_program_v2(i, seed)


def run_one(args):
    i, seed, cc, workroot, qcc_flags = args[:5]
    gen = args[5] if len(args) > 5 else 'v2'
    src, meta = gen_program(i, seed, gen)
    wd = os.path.join(workroot, 'p%04d' % i)
    os.makedirs(wd, exist_ok=True)
    cpath = os.path.join(wd, 'p.c')
    with open(cpath, 'w', encoding='utf-8', newline='\n') as f:
        f.write(src)
    env = dict(os.environ)
    env['QCC_RT_PATH'] = RT
    for k in list(env):
        if k.startswith('QCC_DBG') or k in ('QCC_DUMP', _QCGEN):
            env.pop(k, None)
    gexe = os.path.join(wd, 'g.exe')
    qexe = os.path.join(wd, 'q.exe')
    rec = {'id': i, 'seed': seed}
    try:
        try:
            rg = subprocess.run(['gcc', '-O0', cpath, '-o', gexe], capture_output=True, env=env, timeout=120)
            rec['gcc_compile_rc'] = rg.returncode
            rq = subprocess.run([cc, cpath, '-o', qexe] + list(qcc_flags), capture_output=True, env=env, timeout=120)
            rec['qcc_compile_rc'] = rq.returncode
        except OSError as e:
            rec['same'] = False
            rec['error'] = 'OSError: %s (低内存/页面文件不足？改用 --jobs 1 重试)' % e
            return rec
        if rg.returncode != 0 or rq.returncode != 0:
            rec['same'] = False
            rec['error'] = 'compile: gcc=%d qcc=%d qcc_err=%s' % (
                rg.returncode, rq.returncode,
                (rq.stderr or b'').decode('utf-8', 'replace')[:200])
            return rec
        pg = subprocess.run([gexe], capture_output=True, env=env, timeout=30)
        pq = subprocess.run([qexe], capture_output=True, env=env, timeout=30)
        og = (pg.stdout or b'').decode('utf-8', 'replace').replace('\r\n', '\n').replace('\r', '\n')
        oq = (pq.stdout or b'').decode('utf-8', 'replace').replace('\r\n', '\n').replace('\r', '\n')
        rec['gcc_rc'] = pg.returncode
        rec['qcc_rc'] = pq.returncode
        rec['gcc_checksum'] = og.strip()
        rec['qcc_checksum'] = oq.strip()
        rec['gcc_sha256_16'] = hashlib.sha256((og + '|%d' % pg.returncode).encode('utf-8')).hexdigest()[:16]
        rec['qcc_sha256_16'] = hashlib.sha256((oq + '|%d' % pq.returncode).encode('utf-8')).hexdigest()[:16]
        rec['same'] = (pg.returncode == pq.returncode and og == oq and bool(og.strip()))
    except subprocess.TimeoutExpired:
        rec['same'] = False
        rec['error'] = 'timeout'
    finally:
        shutil.rmtree(wd, ignore_errors=True)
    return rec


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', required=True)
    ap.add_argument('--n', type=int, default=500)
    ap.add_argument('--seed', type=int, default=20261220)
    ap.add_argument('--jobs', type=int, default=2, help='并发数（默认 2；本机内存紧时用 1）')
    ap.add_argument('--json', default=DEFAULT_JSON)
    ap.add_argument('--overwrite-baseline', action='store_true', help='显式允许覆盖既有默认基线 JSON（默认拒绝）')
    ap.add_argument('--keep-diffs', action='store_true')
    ap.add_argument('--qcc-flags', nargs='*', default=[], help='附加给 qcc 的参数（如 -O2 / -O2 --no-mid-all）；默认空=原口径')
    ap.add_argument('--gen', choices=['v1', 'v2'], default='v2', help='生成器版本：v2=深覆盖（N6 默认；pointer/alias/struct/switch/recursion/mixed/overflow/double），v1=旧形态（复现 20261220 基线）')
    a = ap.parse_args(argv)
    cc = os.path.abspath(a.cc)
    if not os.path.exists(cc):
        print('CSMITH_ORACLE FAIL: --cc missing %s' % cc)
        return 2
    workroot = tempfile.mkdtemp(prefix='csmith_shell_')
    t0 = time.time()
    try:
        tasks = [(i, a.seed, cc, workroot, list(a.qcc_flags), a.gen) for i in range(1, a.n + 1)]
        results = []
        with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, a.jobs)) as ex:
            for rec in ex.map(run_one, tasks):
                results.append(rec)
                if len(results) % 50 == 0:
                    bad = sum(1 for r in results if not r.get('same'))
                    print('  ... %d/%d same=%d diff=%d' % (len(results), a.n, len(results) - bad, bad), flush=True)
        bad = [r for r in results if not r.get('same')]
        gcc_ver = subprocess.run(['gcc', '--version'], capture_output=True).stdout.decode(
            'utf-8', 'replace').splitlines()[0].strip()
        csmith_which = shutil.which('csmith')
        out = {
            'schema': 'jiayan-csmith-shell-checksums/1',
            'generator': 'builtin-csmith-shell/' + ('2' if a.gen == 'v2' else '1') + ('' if csmith_which else ' (csmith not on PATH)'),
            'n': a.n,
            'seed': a.seed,
            'n_diff': len(bad),
            'all_same': (len(bad) == 0 and len(results) == a.n),
            'gcc_version': gcc_ver,
            'cc': cc,
            'cc_sha256': __import__('hashlib').sha256(open(cc, 'rb').read()).hexdigest(),
            'elapsed_s': round(time.time() - t0, 2),
            'ub_exemptions': 'manual/UB豁免清单.md (S-3/S-4/S-11/S-13; generator is UB-free by construction)',
            'checksums': [{
                'id': r['id'],
                'gcc_checksum': r.get('gcc_checksum'),
                'qcc_checksum': r.get('qcc_checksum'),
                'gcc_sha256_16': r.get('gcc_sha256_16'),
                'qcc_sha256_16': r.get('qcc_sha256_16'),
                'gcc_rc': r.get('gcc_rc'),
                'qcc_rc': r.get('qcc_rc'),
                'same': r.get('same'),
            } for r in results],
            'diffs': bad[:50],
        }
        if a.json and a.json != 'no-write':
            if (os.path.abspath(a.json) == os.path.abspath(DEFAULT_JSON) and os.path.exists(DEFAULT_JSON)
                    and not a.overwrite_baseline):
                print('REFUSE_OVERWRITE %s（默认基线已存在；冒烟用 --json no-write，另存用 --json <路径>，确需刷新基线加 --overwrite-baseline）' % a.json)
                a.json = 'no-write'
            else:
                os.makedirs(os.path.dirname(os.path.abspath(a.json)), exist_ok=True)
                with open(a.json, 'w', encoding='utf-8', newline='\n') as f:
                    json.dump(out, f, ensure_ascii=False, indent=1)
                    f.write('\n')
        print('CSMITH_ORACLE %s n=%d diff=%d all_same=%s seed=%d jobs=%d elapsed=%.1fs'
              % ('PASS' if out['all_same'] else 'FAIL', a.n, len(bad), out['all_same'],
                 a.seed, a.jobs, out['elapsed_s']))
        if a.json and a.json != 'no-write':
            print('JSON %s' % a.json)
        if bad:
            for r in bad[:10]:
                print('  DIFF id=%d gcc=%r qcc=%r err=%s' % (
                    r['id'], r.get('gcc_checksum'), r.get('qcc_checksum'), r.get('error')))
        return 0 if out['all_same'] else 1
    finally:
        shutil.rmtree(workroot, ignore_errors=True)


if __name__ == '__main__':
    sys.exit(main())
