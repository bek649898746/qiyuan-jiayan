# -*- coding: utf-8 -*-
"""判据：刀2174 的定向闭环（两路 -c，整 .o SHA256 相同）。

用法: python scripts/check_ir_corpus_fixes_2174.py [--cc qcc_zh_v2.exe]

覆盖：
  _t/castsub.c     `((u64*)fp)[0]` 基址求值 + 索引先/基先（gcc 金标准 1234 5678）
  _t/castsub2.c    cast 下标 vs 指针变量下标（g2 对照）
  _t/tccfp.c       tccrun `fp = ((addr_t*)fp)[0]` 最小复现
  tcc/tccrun.c    tccrun 整文件
"""
from qcc_codegen import ENV_VAR as _QCGEN
import argparse
import hashlib
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TCCROOT = r'D:\qiyuan_home\corpus\tinycc-release_0_9_27'
TCC_FLAGS = ['-I', TCCROOT]

CASES = [
    ('_t/castsub.c', [], 'knife2174 castsub'),
    ('_t/castsub2.c', [], 'knife2174 castsub2'),
    ('_t/tccfp.c', [], 'knife2174 tccfp'),
    ('tccrun.c', TCC_FLAGS, 'knife2174 tccrun'),
]


def build(cc, src, out, env, flags):
    return subprocess.run([cc, src, '-c', '-o', out] + flags, capture_output=True, env=env)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(ROOT, 'qcc_zh_v2.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(ROOT, a.cc)
    if not os.path.exists(cc):
        print('[环境] 找不到编译器: %s' % cc)
        return 2
    base = dict(os.environ)
    base[_QCGEN] = 'legacy'
    base['QCC_RT_PATH'] = os.path.join(ROOT, 'srclib', 'qcc_rt.c')
    for k in [k for k in base if k.startswith('QCC_DBG') or k == 'QCC_DUMP']:
        base.pop(k, None)
    tmp = os.path.join(os.environ.get('TEMP', r'C:\Windows\Temp'), 'qccfix_2174')
    os.makedirs(tmp, exist_ok=True)
    bad = 0
    for rel, flags, label in CASES:
        if rel.startswith('tccrun'):
            src = os.path.join(TCCROOT, rel)
        else:
            src = rel if os.path.isabs(rel) else os.path.join(ROOT, rel)
        if not os.path.exists(src):
            print('[MISS] %s (源不存在: %s)' % (label, src))
            bad += 1
            continue
        lo = os.path.join(tmp, 'a.o')
        io_ = os.path.join(tmp, 'b.o')
        r1 = build(cc, src, lo, base, flags)
        env2 = dict(base)
        env2[_QCGEN] = 'ir'
        r2 = build(cc, src, io_, env2, flags)
        if r1.returncode or r2.returncode:
            print('[FAIL] %-24s rc=%d/%d' % (label, r1.returncode, r2.returncode))
            bad += 1
            continue
        h1 = hashlib.sha256(open(lo, 'rb').read()).hexdigest()
        h2 = hashlib.sha256(open(io_, 'rb').read()).hexdigest()
        ok = h1 == h2
        print('[%s] %-24s %s/%s' % ('PASS' if ok else 'FAIL', label, h1[:8], h2[:8]))
        if not ok:
            bad += 1
    print('=== check_ir_corpus_fixes_2174: %s (bad=%d) ===' % ('PASS' if bad == 0 else 'FAIL', bad))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
