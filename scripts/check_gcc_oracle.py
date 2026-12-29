# -*- coding: utf-8 -*-
"""check_gcc_oracle.py — 外尺 gcc 运行期 oracle 集（B-3 · 2026-12-26 虾米）。

三部分（全过 ⟹ rc=0）：
  A. 51 语义锚：默认与 qcc_codegen.ENV_VAR=ir 各跑 tools/semantic_anchors/run_anchors.py，
     均须 51/51 PASS（锚本身以 gcc -O0 输出为期望）。
  B. Csmith 风格薄壳差分：scripts/check_csmith_oracle.py --n 100，diff=0 all_same=True。
  C. 可运行语料抽样（tinycc tests2 的 12 个独立 C 程序，只读语料）：
     同一源 gcc -O0 / qcc 默认 / qcc qcc_codegen.ENV_VAR=ir 三者编译运行，stdout（CRLF 归一）+ rc 全同。

用法: python -X utf8 scripts/check_gcc_oracle.py --cc qcc_zh_seed.exe [--n 100] [--json out.json]
退出码: 0 PASS / 1 FAIL / 2 环境缺件
"""
import argparse
import io
import json
import os
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'scripts'))
from qcc_codegen import ENV_VAR as _QCGEN  # noqa: E402

sys.stdout.reconfigure(encoding='utf-8', errors='replace')

CORPUS_DIR = r'D:\qiyuan_home\corpus\tinycc-release_0_9_27\tests\tests2'
CORPUS_SAMPLES = [
    '00_assignment.c', '02_printf.c', '03_struct.c', '04_for.c', '05_array.c',
    '06_case.c', '07_function.c', '08_while.c', '10_pointer.c', '11_precedence.c',
    '14_if.c', '15_recursion.c',
]


def _norm(b):
    return b.decode('utf-8', 'replace').replace('\r\n', '\n').replace('\r', '\n')


def _run(cmd, env=None, timeout=60):
    try:
        r = subprocess.run(cmd, cwd=ROOT, capture_output=True, env=env, timeout=timeout)
        return r.returncode, r.stdout or b'', r.stderr or b''
    except subprocess.TimeoutExpired:
        return -9, b'', b'TIMEOUT'


def _qcc_env(codegen):
    e = dict(os.environ)
    e.pop(_QCGEN, None)
    e.pop('QCC_IR_STATS', None)
    e['QCC_RT_PATH'] = os.path.join(ROOT, 'srclib', 'qcc_rt.c')
    if codegen:
        e[_QCGEN] = codegen
    return e


def part_anchors(cc):
    res = []
    for tag, extra in [('default', []), ('ir', ['--codegen', 'ir'])]:
        rc, so, se = _run([sys.executable, '-X', 'utf8',
                           os.path.join(ROOT, 'tools', 'semantic_anchors', 'run_anchors.py'),
                           '--cc', cc] + extra, timeout=600)
        txt = so.decode('utf-8', 'replace') + se.decode('utf-8', 'replace')
        ok = (rc == 0 and '51/51 PASS' in txt)
        last = [l.strip() for l in txt.splitlines() if l.strip()][-2:]
        print('[A/%s] rc=%d %s | %s' % (tag, rc, 'PASS' if ok else 'FAIL', ' / '.join(last)))
        res.append({'part': 'anchors', 'variant': tag, 'ok': ok, 'rc': rc, 'tail': last})
    return res


def part_csmith(cc, n):
    rc, so, se = _run([sys.executable, '-X', 'utf8',
                       os.path.join(ROOT, 'scripts', 'check_csmith_oracle.py'),
                       '--cc', cc, '--n', str(n), '--jobs', '3', '--json', 'no-write'], timeout=900)
    txt = so.decode('utf-8', 'replace') + se.decode('utf-8', 'replace')
    ok = (rc == 0 and 'CSMITH_ORACLE PASS' in txt and 'diff=0' in txt and 'all_same=True' in txt)
    last = [l.strip() for l in txt.splitlines() if l.strip()][-2:]
    print('[B/csmith] rc=%d n=%d %s | %s' % (rc, n, 'PASS' if ok else 'FAIL', ' / '.join(last)))
    return [{'part': 'csmith', 'ok': ok, 'rc': rc, 'n': n, 'tail': last}]


def part_o2(cc, n):
    """R5: -O2 语义等价独立 oracle。
    1) 51 锚 用 -O2 跑 run_anchors（输出 == gcc -O0）；
    2) csmith n 用 -O2（输出/rc == gcc -O0）；
    3) 51 锚 逐对断言 `-O2 --no-mid-all` 的 .o 字节 == `-O1` 的 .o 字节；
    4) 可观测性：至少 1 个锚 `-O2` 产物 != `-O1`（证明本 oracle 走得到 -O2 通路）。
    """
    rows = []
    # 1) 51 锚 -O2
    rc, so, se = _run([sys.executable, '-X', 'utf8',
                       os.path.join(ROOT, 'tools', 'semantic_anchors', 'run_anchors.py'),
                       '--cc', cc, '--flags', '-O2'], timeout=600)
    txt = so.decode('utf-8', 'replace') + se.decode('utf-8', 'replace')
    ok = (rc == 0 and '51/51 PASS' in txt)
    last = [l.strip() for l in txt.splitlines() if l.strip()][-2:]
    print('[A/o2] rc=%d %s | %s' % (rc, 'PASS' if ok else 'FAIL', ' / '.join(last)))
    rows.append({'part': 'anchors', 'variant': 'o2', 'ok': ok, 'rc': rc, 'tail': last})
    # 2) csmith -O2
    rc, so, se = _run([sys.executable, '-X', 'utf8',
                       os.path.join(ROOT, 'scripts', 'check_csmith_oracle.py'),
                       '--cc', cc, '--n', str(n), '--jobs', '3', '--json', 'no-write',
                       '--qcc-flags=-O2'], timeout=900)
    txt = so.decode('utf-8', 'replace') + se.decode('utf-8', 'replace')
    ok = (rc == 0 and 'CSMITH_ORACLE PASS' in txt and 'diff=0' in txt and 'all_same=True' in txt)
    last = [l.strip() for l in txt.splitlines() if l.strip()][-2:]
    print('[B/csmith-o2] rc=%d n=%d %s | %s' % (rc, n, 'PASS' if ok else 'FAIL', ' / '.join(last)))
    rows.append({'part': 'csmith', 'variant': 'o2', 'ok': ok, 'rc': rc, 'n': n, 'tail': last})
    # 3) -O2 --no-mid-all == -O1 字节；4) -O2 != -O1 观测
    adir = os.path.join(ROOT, 'tools', 'semantic_anchors', 'anchors')
    names = sorted(f[:-2] for f in os.listdir(adir) if f.endswith('.c')) if os.path.isdir(adir) else []
    tmp = tempfile.mkdtemp(prefix='gcc_oracle_o2_')
    env = _qcc_env(None)
    pair_bad = []
    obs = 0
    for nm in names:
        src = os.path.join(adir, nm + '.c')
        shas = {}
        for tag, flags in [('o1', ['-O1']), ('o2all', ['-O2', '--no-mid-all']), ('o2', ['-O2'])]:
            obj = os.path.join(tmp, nm + '.' + tag + '.o')
            rcc, so2, se2 = _run([cc, src, '-c', '-o', obj] + flags, env=env, timeout=120)
            if rcc != 0 or not os.path.exists(obj):
                pair_bad.append('%s %s compile rc=%d' % (nm, tag, rcc)); shas[tag] = None; continue
            import hashlib
            shas[tag] = hashlib.sha256(open(obj, 'rb').read()).hexdigest()[:16]
        if shas.get('o1') and shas.get('o2all') and shas['o1'] != shas['o2all']:
            pair_bad.append('%s: -O2 --no-mid-all != -O1 (%s/%s)' % (nm, shas['o2all'], shas['o1']))
        if shas.get('o1') and shas.get('o2') and shas['o2'] != shas['o1']:
            obs += 1
    import shutil
    shutil.rmtree(tmp, ignore_errors=True)
    ok3 = (len(names) == 51 and not pair_bad)
    print('[D/o2-pairs] anchors=%d pair_bad=%d (-O2 --no-mid-all == -O1 bytes) %s | %s'
          % (len(names), len(pair_bad), 'PASS' if ok3 else 'FAIL', ' / '.join(pair_bad[:3])))
    rows.append({'part': 'o2_pairs', 'ok': ok3, 'anchors': len(names), 'bad': pair_bad[:10]})
    ok4 = (obs >= 1)
    print('[E/o2-visible] -O2 != -O1 锚数 = %d/%d %s' % (obs, len(names), 'PASS' if ok4 else 'FAIL'))
    rows.append({'part': 'o2_visible', 'ok': ok4, 'diff_anchors': obs, 'total': len(names)})
    return rows


def part_corpus(cc):
    res = []
    if not os.path.isdir(CORPUS_DIR):
        print('[C/corpus] [环境缺件] 无 %s' % CORPUS_DIR)
        return [{'part': 'corpus', 'ok': False, 'rc': 2, 'tail': ['缺语料目录']}]
    tmp = tempfile.mkdtemp(prefix='gcc_oracle_')
    env_base = _qcc_env(None)
    env_ir = _qcc_env('ir')
    allok = True
    for fn in CORPUS_SAMPLES:
        src = os.path.join(CORPUS_DIR, fn)
        if not os.path.exists(src):
            print('[C/corpus] %-20s MISS' % fn); allok = False
            res.append({'part': 'corpus', 'file': fn, 'ok': False}); continue
        stem = os.path.join(tmp, fn[:-2])
        outs = {}
        # gcc 基线
        rc, so, se = _run(['gcc', '-O0', '-w', '-o', stem + '.gcc.exe', src])
        if rc != 0:
            print('[C/corpus] %-20s gcc 编不过: %s' % (fn, se.decode('utf-8', 'replace')[:120]))
            allok = False; res.append({'part': 'corpus', 'file': fn, 'ok': False}); continue
        rcg, og, _ = _run([stem + '.gcc.exe'])
        outs['gcc'] = (rcg, _norm(og))
        good = True
        for tag, env, extra in [('default', env_base, []), ('ir', env_ir, []), ('o2', env_base, ['-O2'])]:
            exe = stem + '.' + tag + '.exe'
            rc2, so2, se2 = _run([cc, src, '-o', exe] + extra, env=env)
            if rc2 != 0 or not os.path.exists(exe):
                print('[C/corpus] %-20s %-7s 编译失败 rc=%d %s' % (fn, tag, rc2, se2.decode('utf-8', 'replace')[:120]))
                good = False; break
            rc3, o3, _ = _run([exe])
            outs[tag] = (rc3, _norm(o3))
            if outs[tag] != outs['gcc']:
                good = False
                print('[C/corpus] %-20s %-7s 输出/rc 与 gcc 不同: rc=%s gcc_rc=%s / out=%r gcc=%r'
                      % (fn, tag, rc3, rcg, outs[tag][1][:90], outs['gcc'][1][:90]))
                break
        if good:
            print('[C/corpus] %-20s SAME (gcc/default/ir/o2 输出+rc 全同: rc=%d out=%r)'
                  % (fn, outs['gcc'][0], outs['gcc'][1][:60]))
        allok = allok and good
        res.append({'part': 'corpus', 'file': fn, 'ok': good,
                    'gcc_rc': rcg, 'gcc_out': outs['gcc'][1][:200],
                    'qcc': {k: list(v) for k, v in outs.items() if k != 'gcc'}})
    return res


def part_csmith_pair(cc, n):
    """N6: csmith v2 程序加 O2 `-c` pair：`-c -O2 --no-mid-all .o` == `-c -O1 .o` 字节；记录 -O2 != -O1 可观测数。"""
    import hashlib, shutil
    sys.path.insert(0, os.path.join(ROOT, 'scripts'))
    import check_csmith_oracle as _cs
    k = max(1, min(n, 12))
    env = _qcc_env(None)
    tmp = tempfile.mkdtemp(prefix='gcc_oracle_cspair_')
    bad = []
    obs = 0
    for i in range(1, k + 1):
        src, meta = _cs.gen_program(i, 20261220, 'v2')
        ap = os.path.join(tmp, 'p%02d.c' % i)
        io.open(ap, 'w', encoding='utf-8', newline='\n').write(src)
        sh = {}
        for tag, flags in [('o1', ['-O1']), ('o2all', ['-O2', '--no-mid-all']), ('o2', ['-O2'])]:
            obj = os.path.join(tmp, 'p%02d.%s.o' % (i, tag))
            rcc, so2, se2 = _run([cc, ap, '-c', '-o', obj] + flags, env=env, timeout=120)
            if rcc != 0 or not os.path.exists(obj):
                bad.append('cs%02d %s compile rc=%d' % (i, tag, rcc)); sh[tag] = None; continue
            sh[tag] = hashlib.sha256(open(obj, 'rb').read()).hexdigest()[:16]
        if sh.get('o1') and sh.get('o2all') and sh['o1'] != sh['o2all']:
            bad.append('cs%02d: -O2 --no-mid-all != -O1 (%s/%s)' % (i, sh['o2all'], sh['o1']))
        if sh.get('o1') and sh.get('o2') and sh['o2'] != sh['o1']:
            obs += 1
    shutil.rmtree(tmp, ignore_errors=True)
    ok = (not bad)
    print('[F/csmith-o2-pairs] csmith=%d pair_bad=%d obs(o2!=o1)=%d %s | %s'
          % (k, len(bad), obs, 'PASS' if ok else 'FAIL', ' / '.join(bad[:3])))
    return [{'part': 'csmith_o2_pairs', 'ok': ok, 'n': k, 'obs': obs, 'bad': bad[:10]}]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(ROOT, 'qcc_zh_seed.exe'))
    ap.add_argument('--n', type=int, default=100)
    ap.add_argument('--json', default='no-write')
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(ROOT, a.cc)
    if not os.path.exists(cc):
        print('[ERR] 缺件: %s' % cc); return 2
    t0 = time.time()
    rows = part_anchors(cc) + part_csmith(cc, a.n) + part_corpus(cc) + part_o2(cc, a.n) + part_csmith_pair(cc, a.n)
    bad = [r for r in rows if not r.get('ok')]
    verdict = 'PASS' if not bad else 'FAIL'
    print('== check_gcc_oracle: %s (parts=%d bad=%d, %.1fs) ==' % (verdict, len(rows), len(bad), time.time() - t0))
    if a.json != 'no-write':
        io.open(a.json, 'w', encoding='utf-8').write(json.dumps({'verdict': verdict, 'rows': rows}, ensure_ascii=False, indent=1))
    return 0 if not bad else 1


if __name__ == '__main__':
    sys.exit(main())
