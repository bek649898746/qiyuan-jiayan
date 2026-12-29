#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""check_mid_corpus —— N4 (2026-12-28): G1 13 套真实语料 `-O2` 健壮性抽样与收口基线。

口径（施工表 v2 · N4）：
  1. `-O2 -c` 与默认（`-O1`）`-c` 的 rc 比较（同一文件同一 flags，唯一差异 = `-O2`）：
       * 默认 0 / -O2 0            -> OK
       * 默认 !=0 / -O2 !=0        -> BOTH-FAIL（pre-existing，不计红；不进 DIFF）
       * 默认 0 / -O2 !=0 或 超时  -> O2-FAIL（**新增红**）
       * 默认 !=0 / -O2 0          -> O2-ONLY-PASS（记录，不计红）
  2. 每套抽文件 pair：`-c -O2 --no-mid-all .o` == `-c -O1 .o` 逐字节（sha256）—— -O2 关中端回 -O1 字节 parity。
  3. 记录 `-O2` 时间（总 / 每套）与失败清单（`--json`）。
  默认：核心 6 套（lua/zlib/libjpeg/sqlite/tcc/redis）每套抽样 `--sample N` 个文件（按大小均匀取样）；
  `--all` → 全 13 套（同抽样）；`--full` → 每套全部文件（收口用；约 30-40 分钟）。
  语料目录只读；产物一律落临时目录。

用法: python -X utf8 scripts/check_mid_corpus.py --cc qcc_zh_seed.exe [--all] [--full] [--sample 4]
        [--sets lua,lua,...] [--json out.json] [--parallel 4] [--timeout-pad 0]
退出码: 0 PASS / 1 FAIL（O2-FAIL / pair 不等）/ 2 环境缺
"""
import argparse
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from qcc_codegen import ENV_VAR as _QCGEN  # noqa: E402  # 唯一真源
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CORE6 = ['lua', 'zlib', 'libjpeg', 'sqlite', 'tcc', 'redis']
PARALLEL_CAP = 4


def load_sets():
    os.environ.setdefault('TEMP', tempfile.gettempdir())
    src = io.open(os.path.join(ROOT, 'scripts', '_r790_scan.py'), encoding='utf-8').read()
    i = src.find('SETS = {')
    d = 0
    end = len(src)
    for j in range(i + len('SETS = '), len(src)):
        if src[j] == '{':
            d += 1
        elif src[j] == '}':
            d -= 1
            if d == 0:
                end = j + 1
                break
    ns = {'os': os, 'TEMP': os.environ.get('TEMP', '')}
    exec(compile(src[:end], '_r790_sets', 'exec'), ns)
    return ns['SETS'], ns['C']


def collect(setname, cfg, C):
    root = os.path.join(C, cfg['root'])
    out = []
    if 'files' in cfg:
        out += list(cfg['files'])
    elif 'multi' in cfg:
        for sub in cfg['multi']:
            d = os.path.join(root, sub)
            if os.path.isdir(d):
                out += [os.path.join(sub, f) for f in sorted(os.listdir(d)) if f.endswith('.c')]
    else:
        if os.path.isdir(root):
            out += sorted(f for f in os.listdir(root) if f.endswith('.c'))
    sk = set(cfg.get('skip', []))
    res = []
    for rel in out:
        p = os.path.join(root, rel)
        if os.path.basename(rel) in sk or not os.path.isfile(p):
            continue
        res.append(rel)
    return res


def sha256(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for c in iter(lambda: f.read(1 << 20), b''):
            h.update(c)
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default='qcc_zh_seed.exe')
    ap.add_argument('--sets', default='')
    ap.add_argument('--all', action='store_true', help='全 13 套（默认核心 6 套）')
    ap.add_argument('--full', action='store_true', help='每套全部文件（收口）；默认抽样')
    ap.add_argument('--sample', type=int, default=4)
    ap.add_argument('--json', default='')
    ap.add_argument('--parallel', type=int, default=4)
    ap.add_argument('--timeout-pad', type=int, default=60, help='O2 档 timeout 在 cfg 基础上加 pad 秒')
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(ROOT, a.cc)
    if not os.path.exists(cc):
        print('[SKIP] 缺编译器: %s' % cc)
        return 2
    SETS, C = load_sets()
    if not os.path.isdir(C):
        print('[SKIP] 缺语料目录: %s' % C)
        return 2
    par = max(1, min(a.parallel, PARALLEL_CAP))
    names = [x for x in a.sets.split(',') if x] or (list(SETS.keys()) if a.all else CORE6)
    names = [n for n in names if n in SETS]
    work = tempfile.mkdtemp(prefix='qcc_midcorpus_')
    base_env = dict(os.environ)
    base_env['QCC_RT_PATH'] = os.path.join(ROOT, 'srclib', 'qcc_rt.c')
    base_env['PYTHONUTF8'] = '1'
    for k in list(base_env):
        if k.startswith('QCC_DBG') or k in (_QCGEN, 'QCC_DUMP', 'QCC_MID_OFF', 'QCC_IR_STATS'):
            base_env.pop(k, None)

    report = {'cc': cc, 'sets': names, 'full': bool(a.full), 'sample': a.sample, 'results': {}}
    bad = []

    def run_cc(src, out, flags, tmo, env):
        t0 = time.time()
        try:
            r = subprocess.run([cc, '-c', src, '-o', out] + flags, capture_output=True, timeout=tmo, env=env, cwd=ROOT)
            rc = r.returncode
            err = ((r.stderr or b'') + (r.stdout or b'')).decode('utf-8', 'replace')
        except subprocess.TimeoutExpired:
            rc = 'TO'
            err = 'TIMEOUT'
            if os.path.exists(out):
                try:
                    os.remove(out)
                except OSError:
                    pass
        return rc, round(time.time() - t0, 2), err[-260:]

    for name in names:
        cfg = SETS[name]
        root = os.path.join(C, cfg['root'])
        flags = [x.replace('{root}', root) for x in cfg.get('flags', [])]
        rels = collect(name, cfg, C)
        if not rels:
            report['results'][name] = {'status': 'NOFILE'}
            print('[SKIP] %-8s 无语料文件' % name)
            continue
        if a.full:
            sel = rels
        else:
            # 按大小均匀取样（含最小/最大附近），避免只测一类
            bysize = sorted(rels, key=lambda r: os.path.getsize(os.path.join(root, r)))
            n = min(a.sample, len(bysize))
            if n <= 1:
                sel = bysize[:1]
            else:
                sel = [bysize[(i * (len(bysize) - 1)) // (n - 1)] for i in range(n)]
                sel = list(dict.fromkeys(sel))
        tmo1 = int(cfg.get('to', 120))
        tmo2 = tmo1 + int(a.timeout_pad)

        def one(rel):
            src = os.path.join(root, rel)
            tag = rel.replace('/', '_').replace('\\', '_')[:-2]
            o1 = os.path.join(work, '%s_%s_o1.o' % (name, tag))
            o2 = os.path.join(work, '%s_%s_o2.o' % (name, tag))
            rc1, t1, e1 = run_cc(src, o1, flags, tmo1, base_env)
            rc2, t2, e2 = run_cc(src, o2, ['-O2'] + flags, tmo2, base_env)
            if rc1 == 0 and rc2 == 0:
                cls = 'OK'
            elif rc1 != 0 and rc2 != 0:
                cls = 'BOTH-FAIL'
            elif rc1 == 0 and rc2 != 0:
                cls = 'O2-FAIL' if rc2 != 'TO' else 'O2-FAIL-TO'
            else:
                cls = 'O2-ONLY-PASS'
            for p in (o1, o2):
                try:
                    if os.path.exists(p):
                        os.remove(p)
                except OSError:
                    pass
            return {'file': rel, 'cls': cls, 'rc1': rc1, 'rc2': rc2, 't1': t1, 't2': t2, 'err2': e2 if cls.startswith('O2-FAIL') else ''}

        t0 = time.time()
        with ThreadPoolExecutor(max_workers=par) as ex:
            res = list(ex.map(one, sel))
        wt = round(time.time() - t0, 1)
        cnt = {}
        for r in res:
            cnt[r['cls']] = cnt.get(r['cls'], 0) + 1
        # pair 抽样: 2 个 OK 文件（无 OK 则跳过该套 pair）
        okfiles = [r['file'] for r in res if r['cls'] == 'OK']
        pair = []
        for rel in okfiles[:2]:
            src = os.path.join(root, rel)
            tag = rel.replace('/', '_').replace('\\', '_')[:-2]
            p_o1 = os.path.join(work, '%s_%s_pair_o1.o' % (name, tag))
            p_n = os.path.join(work, '%s_%s_pair_noall.o' % (name, tag))
            rc_a, _, e_a = run_cc(src, p_o1, ['-O1'] + flags, tmo1, base_env)
            rc_b, _, e_b = run_cc(src, p_n, ['-O2', '--no-mid-all'] + flags, tmo2, base_env)
            okp = (rc_a == 0 and rc_b == 0 and sha256(p_o1) == sha256(p_n))
            pair.append({'file': rel, 'ok': okp, 'a': rc_a, 'b': rc_b,
                         'sha1': sha256(p_o1)[:12] if rc_a == 0 else '', 'shan': sha256(p_n)[:12] if rc_b == 0 else ''})
            if not okp:
                bad.append('%s pair %s: -O2 --no-mid-all .o != -O1 .o (%s/%s rc=%s/%s)' % (name, rel, pair[-1]['sha1'], pair[-1]['shan'], rc_a, rc_b))
            for p in (p_o1, p_n):
                try:
                    if os.path.exists(p):
                        os.remove(p)
                except OSError:
                    pass

        report['results'][name] = {'total': len(res), 'cls': cnt, 'wall_s': wt,
                                   'sum_t1': round(sum(r['t1'] for r in res), 1), 'sum_t2': round(sum(r['t2'] for r in res), 1),
                                   'pair': pair, 'res': res}
        for r in res:
            if r['cls'].startswith('O2-FAIL'):
                bad.append('%s %s: %s (rc1=%s rc2=%s) %s' % (name, r['file'], r['cls'], r['rc1'], r['rc2'], r['err2'].replace('\n', ' ')[-120:]))
        print('[%s] %-8s n=%d ok=%d both-fail=%d o2-fail=%d o2-only=%d pair=%d/%d | t1=%.1fs t2=%.1fs wall=%.1fs' % (
            'PASS' if not any(r['cls'].startswith('O2-FAIL') for r in res) and all(x['ok'] for x in pair) else 'FAIL',
            name, len(res), cnt.get('OK', 0), cnt.get('BOTH-FAIL', 0),
            cnt.get('O2-FAIL', 0) + cnt.get('O2-FAIL-TO', 0), cnt.get('O2-ONLY-PASS', 0),
            sum(1 for x in pair if x['ok']), len(pair),
            sum(r['t1'] for r in res), sum(r['t2'] for r in res), wt), flush=True)
        for x in pair:
            if not x['ok']:
                print('        [pair FAIL] %s %s sha -O1=%s no-mid-all=%s rc=%s/%s' % (name, x['file'], x['sha1'], x['shan'], x['a'], x['b']), flush=True)

    shutil.rmtree(work, ignore_errors=True)
    print('=' * 70)
    print('mid_corpus (N4) 套=%d 文件=%d | O2-FAIL/pair-FAIL=%d' % (
        len(report['results']), sum(v.get('total', 0) for v in report['results'].values()), len(bad)))
    for b in bad[:40]:
        print('  - ' + b)
    print('VERDICT:', 'PASS' if not bad else 'FAIL')
    if a.json:
        open(a.json, 'w', encoding='utf-8', newline='\n').write(json.dumps(report, ensure_ascii=False, indent=1))
    return 0 if not bad else 1


if __name__ == '__main__':
    sys.exit(main())
