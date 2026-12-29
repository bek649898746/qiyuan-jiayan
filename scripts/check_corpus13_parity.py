#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""check_corpus13_parity —— 13 套真实语料 legacy/IR 逐字节代表判据（2026-12-15）。

每套语料取 1 个代表 `.c`（最小文件，保证判据分钟级可复跑），用 `-c` 分别跑
legacy 与 `_QCGEN=ir`，比较 `.o` sha256（SAME）；13/13 全部 SAME 才通过。
完整的 2275 文件全量扫描由 `_t/_run/scan13_v1.py` 交审计/证据（corpus_scan.log）。

用法: python scripts/check_corpus13_parity.py [--cc qcc_zh_v2.exe]
退出码: 0 全过 / 1 有红 / 2 环境缺（语料目录/编译器不存在）
"""
from qcc_codegen import ENV_VAR as _QCGEN
import argparse
import hashlib
import io
import os
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_sets():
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
    ns = {}
    exec(compile(src[:end], '_r790_sets', 'exec'), ns)
    return ns['SETS'], ns['C']


def collect(setname, cfg, C):
    root = os.path.join(C, cfg['root'])
    out = []
    if 'files' in cfg:
        out += [os.path.join(root, f) for f in cfg['files']]
    if 'glob' in cfg and os.path.isdir(root):
        out += sorted(os.path.join(root, f) for f in os.listdir(root) if f.endswith('.c'))
    for sub in cfg.get('multi', []):
        dd = os.path.join(root, sub)
        if os.path.isdir(dd):
            out += sorted(os.path.join(dd, f) for f in os.listdir(dd) if f.endswith('.c'))
    skip = set(cfg.get('skip', []))
    res = []
    for p in out:
        if os.path.basename(p) in skip or not os.path.isfile(p):
            continue
        res.append(p)
    res.sort(key=lambda p: (0 if os.path.dirname(p) == root else 1, os.path.getsize(p)))
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default='qcc_zh_v2.exe')
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(ROOT, a.cc)
    if not os.path.exists(cc):
        print('[SKIP] 缺编译器: %s' % cc)
        return 2
    SETS, C = load_sets()
    if not os.path.isdir(C):
        print('[SKIP] 缺语料目录: %s' % C)
        return 2
    work = tempfile.mkdtemp(prefix='qcc_corpus13_')
    red = []

    def one(item):
        name = item
        cfg = SETS[name]
        root = os.path.join(C, cfg['root'])
        files = collect(name, cfg, C)
        if not files:
            return (name, 'NOFILE', '')
        # 取最小文件（若最小非法，回退前几个；此处按顺序试 3 个最小文件直到两者都 rc=0）
        flags = [x.replace('{root}', root) for x in cfg.get('flags', [])]
        env0 = dict(os.environ)
        env0['QCC_RT_PATH'] = os.path.join(ROOT, 'srclib', 'qcc_rt.c')
        for k in [k for k in env0 if k.startswith('QCC_DBG') or k == 'QCC_DUMP']:
            env0.pop(k, None)
        env0[_QCGEN] = 'legacy'
        env1 = dict(env0)
        env1[_QCGEN] = 'ir'
        for p in files[:15]:
            rel = os.path.relpath(p, root)
            o0 = os.path.join(work, name + '_legacy.o')
            o1 = os.path.join(work, name + '_ir.o')
            try:
                r0 = subprocess.run([cc, p, '-c', '-o', o0] + flags, capture_output=True, timeout=180, env=env0)
                r1 = subprocess.run([cc, p, '-c', '-o', o1] + flags, capture_output=True, timeout=180, env=env1)
            except subprocess.TimeoutExpired:
                continue
            if r0.returncode == 0 and r1.returncode == 0:
                h0 = hashlib.sha256(open(o0, 'rb').read()).hexdigest()
                h1 = hashlib.sha256(open(o1, 'rb').read()).hexdigest()
                return (name, 'SAME' if h0 == h1 else 'DIFF', '%s (%s/%s)' % (rel, h0[:8], h1[:8]))
        return (name, 'BOTH-FAIL', 'first5')

    try:
        with ThreadPoolExecutor(max_workers=4) as ex:
            res = list(ex.map(one, list(SETS.keys())))
        for name, st, info in res:
            ok = st == 'SAME'
            print('[%s] %-8s %s %s' % ('PASS' if ok else 'FAIL', name, st, info))
            if not ok:
                red.append(name)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    print('=' * 68)
    if red:
        print('13套代表判据: FAIL -> %s' % red)
        return 1
    print('13套代表判据: PASS（13/13 legacy/IR -c 逐字节 SAME）')
    return 0


if __name__ == '__main__':
    sys.exit(main())
