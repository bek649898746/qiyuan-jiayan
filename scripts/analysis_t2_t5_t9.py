#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""analysis_t2_t5_t9.py — 学术落地套 T2 / T5 / T9 量具 (只读; 不改甲言源码)

  T2 干扰 loss (code 字节口径, 数据 = 路D sweep3.csv 4 bench × 51 开关 vsFull):
       Σ(单开关 Δ) / 全开 Δ; 分别报 正贡献和 / 含负贡献和 / 零贡献开关数。
       (LLVM passview 46.35% 是 runtime 口径; 本机单 bench runtime 噪声 ±13–30% ⟹ 此处用可复算的 code 字节口径并标注)
  T9 (体积, geo) Pareto: 当前固定点编译器 6 bench × (off / peep-only / full 全通道):
       asm_zh 自报 (N bytes code) × runtime min-of-10; 给出 Pareto 点与「只增体积不增性能」候选开关
       (vsFull < 0 = 关掉更小 ⟹ 该开关在净增体积; 逐类别当独立性能收益)。
  T5 离线 harvester: 6 bench × 51 开关 code 字节全扫 ⟹ 6 bench 严格 0 字节贡献的开关 (退役候选);
       加 甲言 asm 指令 bigram 直方图 (top 20) 作为离线规则挖掘底表。

用法: python -X utf8 scripts/analysis_t2_t5_t9.py --cc qcc_zh_seed.exe --csv <sweep3.csv> --json out.json
"""
import argparse, collections, csv, hashlib, json, os, re, shutil, subprocess, sys, tempfile, time
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BENCH = ['loopsum', 'bitops', 'frames', 'ptrchain', 'bigbench', 'calls']

def sha8(p):
    return hashlib.sha256(open(p, 'rb').read()).hexdigest()[:8]

def code_bytes(txt):
    m = re.search(r'\((\d+) bytes code', txt)
    return int(m.group(1)) if m else None

def run_min(exe, n=10, warm=2):
    """返回 (best_ms, ok)；ok=False 当任一运行 rc!=0（如 -Opt 链产出的 exe 崩 0xC0000005）."""
    for _ in range(warm):
        r = subprocess.run([exe], capture_output=True, timeout=30)
        if r.returncode != 0:
            return None, False
    best = None
    for _ in range(n):
        t = time.perf_counter()
        r = subprocess.run([exe], capture_output=True, timeout=30)
        ms = (time.perf_counter() - t) * 1000.0
        if r.returncode != 0:
            return None, False
        if best is None or ms < best:
            best = ms
    return best, True

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default='qcc_zh_seed.exe')
    ap.add_argument('--csv', default='')
    ap.add_argument('--json', default='')
    ap.add_argument('--skip-sweep', action='store_true')
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(ROOT, a.cc)
    opt = os.path.join(ROOT, 'opt_zh.exe')
    asmzh = os.path.join(ROOT, 'asm_zh.exe')
    for x in (cc, opt, asmzh):
        if not os.path.exists(x):
            print('[环境] 缺:', x); return 2
    print('compilers: cc sha8=%s opt_zh sha8=%s asm_zh sha8=%s' % (sha8(cc), sha8(opt), sha8(asmzh)))
    env = dict(os.environ)
    for k in list(env):
        if k.startswith('QCC_'): env.pop(k, None)
    env['QCC_RT_PATH'] = os.path.join(ROOT, 'srclib', 'qcc_rt.c')
    res = {'cc_sha8': sha8(cc), 'opt_zh_sha8': sha8(opt), 'asm_zh_sha8': sha8(asmzh)}
    wd = tempfile.mkdtemp(prefix='qcc_ttasks_')

    # ---------- T2 (4 bench switch data from 路D sweep3.csv) ----------
    if a.csv and os.path.exists(a.csv):
        rows = list(csv.DictReader(open(a.csv, encoding='utf-8-sig')))
        benches = sorted(set(r['bench'] for r in rows))
        t2 = {'per_bench': {}, 'switches': sorted(set(r['sw'] for r in rows if r['sw'].startswith('--') and r['sw'] != '--peep-only'))}
        union_zero = None
        for b in benches:
            no = int([r for r in rows if r['bench'] == b and r['sw'] == '(NO-OPT)'][0]['code'])
            base = int([r for r in rows if r['bench'] == b and r['sw'] == 'BASE_full'][0]['code'])
            ss = [r for r in rows if r['bench'] == b and r['sw'].startswith('--') and r['sw'] != '--peep-only']
            vals = [int(r['vsFull']) for r in ss]
            full_save = no - base
            ssum = sum(vals); pos = sum(v for v in vals if v > 0); neg = sum(v for v in vals if v < 0)
            z = set(r['sw'] for r in ss if int(r['vsFull']) == 0)
            union_zero = z if union_zero is None else (union_zero & z)
            t2['per_bench'][b] = {'full_save_bytes': full_save, 'single_sum': ssum, 'positive_sum': pos,
                                  'negative_sum': neg, 'zero_switches': len(z),
                                  'loss_pct_vs_single_sum': round((ssum - full_save) * 100.0 / ssum, 1) if ssum else None,
                                  'loss_pct_vs_positive': round((pos - full_save) * 100.0 / pos, 1) if pos else None}
        t2['n_switches'] = len(t2['switches'])
        t2['zero_all4'] = sorted(union_zero or [])
        t2['n_zero_all4'] = len(t2['zero_all4'])
        res['T2'] = t2
        print('== T2 (源码字节 口径, sweep3.csv, %d 开关)' % t2['n_switches'])
        for b, v in t2['per_bench'].items():
            print('  %-9s full_save=%4d single_sum=%4d pos=%4d neg=%4d zero_sw=%2d loss(single)=%s%% loss(pos)=%s%%' % (
                b, v['full_save_bytes'], v['single_sum'], v['positive_sum'], v['negative_sum'], v['zero_switches'],
                v['loss_pct_vs_single_sum'], v['loss_pct_vs_positive']))
        print('  4 bench 严格 0 开关: %d/%d' % (t2['n_zero_all4'], t2['n_switches']))

    # ---------- build asm for 6 bench ----------
    asm = {}; full_code = {}; size = {}
    for b in BENCH:
        c = os.path.join(ROOT, 'bench', b + '.c')
        base = os.path.join(wd, b)
        r = subprocess.run([cc, c, '-S', '-o', base], cwd=ROOT, env=env, capture_output=True, timeout=120)
        if r.returncode != 0:
            print('cc -S fail', b, (r.stdout + r.stderr).decode('utf-8', 'replace')[:200]); continue
        asm[b] = base + '.asm'
    def assemble(asmfile, exe):
        r = subprocess.run([asmzh, asmfile, '-o', exe], cwd=ROOT, env=env, capture_output=True, timeout=120)
        txt = ((r.stdout or b'') + (r.stderr or b'')).decode('utf-8', 'replace')
        return r.returncode, code_bytes(txt)
    def optimize(src_asm, out_asm, sw=None):
        cmd = [opt, src_asm, '-o', out_asm] + ([sw] if sw else [])
        return subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True, timeout=120)

    # ---------- T9: off/peep/full size + runtime ----------
    t9 = {'points': {}, 'per_bench': {}}
    for b in BENCH:
        if b not in asm: continue
        rec = {}
        for mode, sw in [('off', None), ('peep', '--peep-only'), ('full', None)]:
            if mode == 'off':
                out_asm = asm[b]
            else:
                out_asm = os.path.join(wd, b + '.' + mode + '.asm')
                r = optimize(asm[b], out_asm, sw)
                if r.returncode != 0:
                    rec[mode] = {'err': 'opt fail'}; continue
            exe = os.path.join(wd, b + '.' + mode + '.exe')
            rc, cb = assemble(out_asm, exe)
            if rc != 0:
                rec[mode] = {'err': 'asm fail'}; continue
            ms, okrun = run_min(exe, n=10, warm=2)
            rec[mode] = {'code': cb, 'ms': round(ms, 1) if okrun else None, 'run_ok': okrun}
        t9['per_bench'][b] = rec
        def _fmt(m):
            r = rec.get(m, {})
            return '%s/%s' % (r.get('code'), (('%.1fms' % r['ms']) if r.get('ms') is not None else 'RUN_FAIL'))
        print('== T9 bench %-8s off=%s peep=%s full=%s' % (b, _fmt('off'), _fmt('peep'), _fmt('full')))
    import math
    for m in ('off', 'peep', 'full'):
        cs = [t9['per_bench'][b][m]['code'] for b in BENCH if m in t9['per_bench'].get(b, {}) and t9['per_bench'][b][m].get('code') is not None]
        ms = [t9['per_bench'][b][m]['ms'] for b in BENCH if m in t9['per_bench'].get(b, {}) and t9['per_bench'][b][m].get('ms') is not None]
        if cs and ms:
            t9['points'][m] = {'total_code_bytes': sum(cs), 'geo_ms': round(math.exp(sum(math.log(x) for x in ms) / len(ms)), 1)}
    # geo speedup relative to off
    if 'off' in t9['points']:
        for m in ('peep', 'full'):
            if m in t9['points']:
                t9['points'][m]['geo_x_vs_off'] = round(t9['points']['off']['geo_ms'] / t9['points'][m]['geo_ms'], 4)
                t9['points'][m]['size_pct_vs_off'] = round((t9['points'][m]['total_code_bytes'] - t9['points']['off']['total_code_bytes']) * 100.0 / t9['points']['off']['total_code_bytes'], 2)
        print('== T9 Pareto points:', json.dumps(t9['points'], ensure_ascii=False))
    res['T9'] = t9

    # ---------- T5: 6-bench switch sweep (code bytes) + bigram ----------
    if not a.skip_sweep and 'T2' in res:
        sws = res['T2']['switches']
        t5 = {'per_sw': {}, 'this_cc_full_code': {}, 'zero_all6': [], 'negative': []}
        for b in BENCH:
            if b not in asm: continue
            # full code for this compiler
            fa = os.path.join(wd, b + '.full.asm')
            if not os.path.exists(fa):
                optimize(asm[b], fa, None)
            rc, fcb = assemble(fa, os.path.join(wd, b + '.full.exe'))
            t5['this_cc_full_code'][b] = fcb
        for sw in sws:
            per = {}
            for b in BENCH:
                if b not in asm: continue
                oa = os.path.join(wd, 'sw_%s_%s.asm' % (sw.replace('-', ''), b))
                r = optimize(asm[b], oa, sw)
                if r.returncode != 0:
                    per[b] = None; continue
                rc, cb = assemble(oa, os.path.join(wd, 'sw_tmp.exe'))
                per[b] = (cb - t5['this_cc_full_code'][b]) if (cb is not None and t5['this_cc_full_code'].get(b) is not None) else None
            t5['per_sw'][sw] = per
            vals = [v for v in per.values() if v is not None]
            if vals and all(v == 0 for v in vals):
                t5['zero_all6'].append(sw)
            if vals and all(v <= 0 for v in vals) and any(v < 0 for v in vals):
                t5['negative'].append(sw)
        res['T5'] = {k: t5[k] for k in ('per_sw', 'this_cc_full_code', 'zero_all6', 'negative')}
        print('== T5 6-bench 严格 0 开关: %d/%d' % (len(t5['zero_all6']), len(sws)))
        print('   ', ', '.join(t5['zero_all6']))
        print('== T5 净增体积(关掉更小) 开关:', ', '.join(t5['negative']))
        # bigram histogram
        bg = collections.Counter(); n_ins = 0
        for b in BENCH:
            if b not in asm: continue
            prev = None
            for l in open(asm[b], encoding='utf-8', errors='replace'):
                if not l.startswith(' ') or l.strip().startswith(';') or l.strip().startswith('.'):
                    continue
                tok = l.strip().split()[0]
                if tok.startswith('.') or tok.endswith(':'):
                    prev = None; continue
                n_ins += 1
                if prev is not None:
                    bg[(prev, tok)] += 1
                prev = tok
        res['T5']['bigram_top20'] = [[a_, b_, c] for (a_, b_), c in bg.most_common(20)]
        res['T5']['distinct_bigrams'] = len(bg)
        res['T5']['total_ins_lines'] = n_ins
        print('== T5 bigram: lines=%d distinct=%d top5=%s' % (n_ins, len(bg), bg.most_common(5)))

    shutil.rmtree(wd, ignore_errors=True)
    if a.json:
        open(a.json, 'w', encoding='utf-8').write(json.dumps(res, ensure_ascii=False, indent=1))
        print('json:', a.json)
    return 0

if __name__ == '__main__':
    sys.exit(main())
