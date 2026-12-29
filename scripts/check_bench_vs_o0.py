#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""check_bench_vs_o0.py — D1599 刀 0: 「默认档 6 bench vs gcc -O0」 判据闸。

口径（D1599 §四 刀 0）：
  * 6 个 bench：bench/{loopsum,bitops,frames,ptrchain,bigbench,calls}.c
  * 编译：qcc 默认档（不带 -Opt）：`<cc> bench/x.c -o x.exe`；对照：`gcc -O0 bench/x.c -o x.exe`
  * 同轮交替采样（qcc→gcc / gcc→qcc 逐轮互换，抵消顺序偏差）；min-of-N（N≥10，默认 10）；
    warmup 丢弃前 2 次；每次 run timeout=120s；env 清 qcc_codegen.ENV_VAR / QCC_TEST_BIN / QCC_DBG_TIME
  * ratio = min(qcc) / min(gcc)，输出 6 个 ratio + 几何均值
  * 先决层（硬）：6 程序 stdout eq=True；51 语义锚 51/51 PASS；cc_sha8 与 state_map 一致
  * 性能层（软）：不拦「仍然慢」，只拦「相对基线恶化 > +15%」→ RED（需 --baseline 旧 json）
  * 输出一行 JSON（--json 落盘）+ 人读摘要；verdict PASS/FAIL 以先决层 + 无退化为准

用法：
  python -X utf8 scripts\\check_bench_vs_o0.py --cc qcc_zh_seed.exe --n 10 --json out.json
  python -X utf8 scripts\\check_bench_vs_o0.py --cc qcc_zh_v2.exe --baseline <基线 json>
"""
import argparse, hashlib, json, math, os, subprocess, sys, tempfile, time
from qcc_codegen import ENV_VAR as _QCGEN  # 唯一真源 (qcc_codegen_single_check)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GCC = r'C:\mingw-w64\bin\gcc.exe'
BENCHES = ['loopsum', 'bitops', 'frames', 'ptrchain', 'bigbench', 'calls']
STRIP_ENV = (_QCGEN, 'QCC_TEST_BIN', 'QCC_DBG_TIME', 'QCC_MEM_REPORT', 'QCC_PROF2',
             'QCC_DBG_PPOUT', 'QCC_DUMP', 'QCC_IR_STATS')


def clean_env():
    e = dict(os.environ)
    for k in STRIP_ENV:
        e.pop(k, None)
    return e


def run_cap(cmd, timeout, env):
    t0 = time.perf_counter()
    try:
        r = subprocess.run(cmd, cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=timeout)
        dt = (time.perf_counter() - t0) * 1000.0
        return r.returncode, dt
    except subprocess.TimeoutExpired:
        return -9, (time.perf_counter() - t0) * 1000.0


def run_out(cmd, timeout, env):
    r = subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True, timeout=timeout)
    return r.returncode, r.stdout, r.stderr


def sha8(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()[:8].upper()


def state_map_src_sha8():
    p = os.path.join(ROOT, 'state_map.json')
    try:
        d = json.load(open(p, encoding='utf-8'))
        return d.get('source_sha256', '')[:8].upper(), d.get('source_sha256', '')
    except Exception:
        return '', ''


def check_anchors(cc, env, timeout):
    """51 语义锚：调仓库自带 run_anchors.py。返回 (pass_n, total, rc, tail)。"""
    ra = os.path.join(ROOT, 'tools', 'semantic_anchors', 'run_anchors.py')
    if not os.path.exists(ra):
        return 0, 0, -1, 'run_anchors.py missing'
    try:
        r = subprocess.run([sys.executable, '-X', 'utf8', ra, '--cc', cc], cwd=ROOT, env=env,
                           capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return 0, 0, -9, 'timeout'
    out = (r.stdout or b'').decode('utf-8', 'replace') + (r.stderr or b'').decode('utf-8', 'replace')
    pn, tn = 0, 0
    for line in out.splitlines():
        if '语义锚:' in line and 'PASS' in line:
            try:
                seg = line.split('语义锚:')[1].strip().split()[0]
                a, b = seg.split('/')
                pn, tn = int(a), int(b[:b.find('PASS')].strip() if not b.isdigit() else b)
            except Exception:
                pass
    tail = '\n'.join(out.strip().splitlines()[-4:])
    return pn, tn, r.returncode, tail


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default='qcc_zh_seed.exe')
    ap.add_argument('--n', type=int, default=10)
    ap.add_argument('--warmup', type=int, default=2)
    ap.add_argument('--timeout', type=float, default=120.0)
    ap.add_argument('--json', default='')
    ap.add_argument('--baseline', default='')
    ap.add_argument('--outdir', default='')
    ap.add_argument('--skip-anchors', action='store_true')
    ap.add_argument('--allow-unexpected-cc', action='store_true', help='开发中间量：不要求 cc_sha8==$expected（正式闸不许用）')
    a = ap.parse_args()
    if a.n < 10:
        print('WARN: --n %d < 10 (check_bench_contract: eligible_for_external 需 n>=10)' % a.n)
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(ROOT, a.cc)
    if not os.path.exists(cc):
        print('FAIL: cc not found: %s' % cc); sys.exit(2)
    if not os.path.exists(GCC):
        print('FAIL: gcc not found: %s' % GCC); sys.exit(2)
    env = clean_env()
    tmp = tempfile.mkdtemp(prefix='_bvo0_')
    outdir = a.outdir or tmp
    os.makedirs(outdir, exist_ok=True)

    res = {'cc': os.path.basename(cc), 'cc_sha8': sha8(cc), 'n': a.n, 'warmup': a.warmup,
           'gcc_flags': ['-O0', '-march=znver3'],
           'time': time.strftime('%Y-%m-%d %H:%M:%S'), 'benches': {}, 'eq_all': True,
           'anchors': None, 'degraded': [], 'verdict': 'PASS'}

    # 先决层: cc_sha8 必须 == build_zh.ps1 的 $expected（防测到旧 exe）；state_map.source_sha256 对当前源一致
    sm8, smfull = state_map_src_sha8()
    res['state_map_src_sha8'] = sm8
    try:
        import re as _re
        _b = open(os.path.join(ROOT, 'scripts', 'build_zh.ps1'), encoding='utf-8', errors='replace').read()
        _m = _re.search(r"^\$expected\s*=\s*'([0-9A-Fa-f]{8})'", _b, _re.M)
        res['expected_fixed'] = _m.group(1).upper() if _m else '?'
    except Exception:
        res['expected_fixed'] = '?'
    res['cc_matches_expected'] = (res['cc_sha8'] == res['expected_fixed'])
    try:
        _src = os.path.join(ROOT, 'srclib_jiayan', 'qcc_zh.jy')
        _h = hashlib.sha256(open(_src, 'rb').read()).hexdigest()
        res['source_sha256_ok'] = (_h == smfull and bool(smfull))
    except Exception:
        res['source_sha256_ok'] = False

    for b in BENCHES:
        src = os.path.join('bench', b + '.c')
        qx = os.path.join(tmp, b + '_qcc.exe')
        gx = os.path.join(tmp, b + '_gcc.exe')
        rq = subprocess.run([cc, src, '-o', qx], cwd=ROOT, env=env, capture_output=True, timeout=300)
        if rq.returncode != 0 or not os.path.exists(qx):
            print('FAIL: qcc compile %s rc=%s %s' % (b, rq.returncode, rq.stderr[:200])); sys.exit(1)
        rg = subprocess.run([GCC, '-O0', '-march=znver3', src, '-o', gx], cwd=ROOT, env=env, capture_output=True, timeout=300)  # D1608 硬约束: 闸必须显式写 -march
        if rg.returncode != 0 or not os.path.exists(gx):
            print('FAIL: gcc compile %s rc=%s' % (b, rg.returncode)); sys.exit(1)
        # stdout 对比（各跑 1 次）
        rcq, oq, _ = run_out([qx], a.timeout, env)
        rcg, og, _ = run_out([gx], a.timeout, env)
        # 逐字节同一 前 先 归一 行尾: gcc 在 Windows 文本模式 输出 CRLF, qcc 输出 LF
        # （与 tools/semantic_anchors/run_anchors.py 的 _norm 同口径）
        def _norm(b): return b.replace(b'\r\n', b'\n').replace(b'\r', b'\n')
        eq = (rcq == 0 and rcg == 0 and _norm(oq) == _norm(og))
        open(os.path.join(outdir, b + '_qcc.out'), 'wb').write(oq)
        open(os.path.join(outdir, b + '_gcc.out'), 'wb').write(og)
        if not eq:
            res['eq_all'] = False
        # warmup
        for _ in range(a.warmup):
            run_cap([qx], a.timeout, env); run_cap([gx], a.timeout, env)
        tq, tg = [], []
        for r in range(a.n):
            if r % 2 == 0:
                _, d1 = run_cap([qx], a.timeout, env); tq.append(d1)
                _, d2 = run_cap([gx], a.timeout, env); tg.append(d2)
            else:
                _, d2 = run_cap([gx], a.timeout, env); tg.append(d2)
                _, d1 = run_cap([qx], a.timeout, env); tq.append(d1)
        qmin, gmin = min(tq), min(tg)
        ratio = qmin / gmin if gmin > 0 else float('inf')
        res['benches'][b] = {'ratio': round(ratio, 3), 'qcc_min_ms': round(qmin, 1), 'gcc_min_ms': round(gmin, 1),
                             'eq': eq, 'qcc_rc': rcq}
        print('  %-9s qcc %7.1f ms  gcc-O0 %7.1f ms  ratio %5.2fx  eq=%s' % (b, qmin, gmin, ratio, eq))

    ratios = [v['ratio'] for v in res['benches'].values()]
    res['geo_mean'] = round(math.exp(sum(math.log(r) for r in ratios) / len(ratios)), 3)
    res['max_ratio'] = max(ratios)
    res['matched_o0'] = all(r <= 1.1 for r in ratios)

    if not a.skip_anchors:
        pn, tn, arc, tail = check_anchors(a.cc if not os.path.isabs(a.cc) else cc, env, 900)
        res['anchors'] = {'pass': pn, 'total': tn, 'rc': arc, 'tail': tail}

    if a.baseline and os.path.exists(a.baseline):
        bd = json.load(open(a.baseline, encoding='utf-8'))
        for b, v in res['benches'].items():
            br = bd.get('benches', {}).get(b, {}).get('ratio')
            if br and v['ratio'] > br * 1.15:
                res['degraded'].append('%s %.2f->%.2f (baseline %.2f)' % (b, br, v['ratio'], br))
    if res['degraded'] or not res['eq_all'] or (res.get('anchors') and (res['anchors']['pass'] != res['anchors']['total'] or res['anchors']['rc'] != 0)) or (not res['cc_matches_expected'] and not a.allow_unexpected_cc) or (not res.get('source_sha256_ok', False) and not a.allow_unexpected_cc):
        res['verdict'] = 'FAIL'

    print('-' * 78)
    print('  geo-mean ratio = %.3fx   max = %.2fx   matched(<=1.1)=%s   eq_all=%s' % (
        res['geo_mean'], res['max_ratio'], res['matched_o0'], res['eq_all']))
    if res.get('anchors'):
        print('  anchors: %d/%d rc=%s' % (res['anchors']['pass'], res['anchors']['total'], res['anchors']['rc']))
    if res['degraded']:
        print('  DEGRADED(>+15%%): %s' % res['degraded'])
    print('  cc=%s sha8=%s  expected_fixed=%s match=%s  state_map_src_sha_ok=%s' % (
        res['cc'], res['cc_sha8'], res['expected_fixed'], res['cc_matches_expected'], res.get('source_sha256_ok')))
    print('VERDICT: %s' % res['verdict'])
    if a.json:
        open(a.json, 'w', encoding='utf-8').write(json.dumps(res, ensure_ascii=False, indent=1))
    sys.exit(0 if res['verdict'] == 'PASS' else 1)


if __name__ == '__main__':
    main()
