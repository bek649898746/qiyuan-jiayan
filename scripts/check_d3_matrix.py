# -*- coding: utf-8 -*-
"""check_d3_matrix —— D3 两后端一致矩阵（全部锚文件 · 2026-12-19；基线 1495，机制深度补锚后随实际数）.

对每个 scripts/feat_zh_*.c 锚分别以默认(legacy)与 _QCGEN=ir 编译 -c 到 .o：
  · 两者 rc==0：比 .o 的 SHA256，一致计入 SAME，不一致计 DIFF；
  · 两者 rc!=0：比 rc 与规范化诊断文本，一致计入 BOTH-FAIL-SAME，不一致计 DIFF；
  · 一边成功一边失败：计 DIFF（UNIMPL 单列）。
用法: python scripts/check_d3_matrix.py [--cc <exe>] [--workers 2] [--outdir <dir>]
退出码: 0 = 全部锚一致 (DIFF=0，且结果数==锚数；不把总数写死为 1495，新增锚自动纳入)。
"""
from qcc_codegen import ENV_VAR as _QCGEN
import argparse, glob, hashlib, io, os, re, shutil, subprocess, sys, tempfile, threading, time
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
from concurrent.futures import ThreadPoolExecutor

def sha(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for c in iter(lambda: f.read(1 << 20), b''):
            h.update(c)
    return h.hexdigest()

def norm_msg(s):
    # drop temp paths / pid-dependent pieces; keep error codes & messages
    s = re.sub(r'[A-Za-z]:\\[^\s\'"]+', '<path>', s)
    s = re.sub(r'/[^\s\'"]+', '<path>', s)
    return s.strip()

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.environ.get('QCC_TEST_BIN') or os.path.join(ROOT, 'qcc_zh_v2.exe'))
    ap.add_argument('--workers', type=int, default=2)
    ap.add_argument('--outdir', default=None)
    ap.add_argument('--pattern', default='feat_zh_*.c')
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(ROOT, a.cc)
    if not os.path.exists(cc):
        print('[FAIL] 编译器不存在: %s' % cc); return 2
    anchors = sorted(glob.glob(os.path.join(ROOT, 'scripts', a.pattern)))
    print('anchors:', len(anchors), 'cc:', os.path.basename(cc), 'workers:', a.workers)
    outdir = a.outdir or tempfile.mkdtemp(prefix='d3_matrix_', dir=os.environ.get('QCC_TMP_ROOT') or None)
    os.makedirs(outdir, exist_ok=True)
    base_env = dict(os.environ)
    base_env['QCC_RT_PATH'] = os.path.join(ROOT, 'srclib', 'qcc_rt.c')
    base_env['PYTHONIOENCODING'] = 'utf-8'
    for k in list(base_env):
        if k.startswith('QCC_DBG') or k in ('QCC_DUMP', _QCGEN):
            base_env.pop(k)
    t0 = time.time()
    lock = threading.Lock()
    results = []
    def one(src):
        stem = os.path.splitext(os.path.basename(src))[0]
        lo = os.path.join(outdir, stem + '.leg.o')
        io_ = os.path.join(outdir, stem + '.ir.o')
        res = []
        for ir, outp in ((False, lo), (True, io_)):
            env = dict(base_env)
            if ir:
                env[_QCGEN] = 'ir'
            try:
                r = subprocess.run([cc, src, '-c', '-o', outp], capture_output=True, env=env, cwd=ROOT, timeout=180)
                rc = r.returncode
                msg = norm_msg(((r.stdout or b'') + (r.stderr or b'')).decode('utf-8', 'replace'))
            except subprocess.TimeoutExpired:
                rc = -99; msg = 'TIMEOUT'
            res.append((rc, msg, outp))
        (rcl, ml, pl), (rci, mi, pi) = res
        if rcl == 0 and rci == 0:
            hl, hi = sha(pl), sha(pi)
            st = 'SAME' if hl == hi else 'DIFF'
            det = '%s/%s' % (hl[:12], hi[:12])
            return (stem, st, det)
        if rcl != 0 and rci != 0:
            st = 'BOTH-FAIL-SAME' if (rcl == rci and ml == mi) else 'DIFF'
            return (stem, st, 'rc=%d/%d' % (rcl, rci))
        st = 'UNIMPL' if 'IR-BACKEND-UNIMPL' in mi else 'DIFF'
        return (stem, st, 'rc=%d/%d' % (rcl, rci))
    with ThreadPoolExecutor(max_workers=a.workers) as ex:
        for i, r in enumerate(ex.map(one, anchors), 1):
            results.append(r)
            if i % 100 == 0:
                print('  [%d/%d] %.1fs' % (i, len(anchors), time.time() - t0), flush=True)
    counts = {}
    for _, st, _ in results:
        counts[st] = counts.get(st, 0) + 1
    diff = [r for r in results if r[1] != 'SAME' and r[1] != 'BOTH-FAIL-SAME']
    print('D3 结果:', counts, '用时 %.1fs' % (time.time() - t0))
    for r in diff[:80]:
        print('  DIFF', r)
    logp = os.path.join(outdir, 'd3_matrix.log')
    with io.open(logp, 'w', encoding='utf-8', newline='\n') as f:
        f.write('# D3 matrix cc=%s anchors=%d counts=%r\n' % (os.path.basename(cc), len(anchors), counts))
        for r in results:
            f.write('%s\t%s\t%s\n' % r)
    ok = (len(results) == len(anchors) and len(anchors) > 0 and len(diff) == 0)
    print('LOG:', logp)
    print('=== D3 矩阵: %s（一致 %d/%d）===' % ('PASS' if ok else 'FAIL', len(results) - len(diff), len(results)))
    return 0 if ok else 1

if __name__ == '__main__':
    sys.exit(main())
