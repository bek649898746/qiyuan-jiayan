# -*- coding: utf-8 -*-
"""结构体局部取址形态回归（刀2064）。

判据：下列文件 legacy 与 IR 的 **.o 全量 SHA256 相同** ——
  · `git/builtin/clone.c`（结构体局部成员的地址：legacy `lea slot` vs IR `mov slot`）
  · `git/reftable/readwrite_test.c`

用法：python scripts/check_ir_struct_addr.py [--cc qcc_zh_v2.exe]
"""
from qcc_codegen import ENV_VAR as _QCGEN
import argparse
import hashlib
import os
import subprocess
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GIT = r'C:\Users\Administrator\Desktop\git-2.45.2'

FLAGS = ['-I', os.path.join(REPO, 'compat_prelude.h'),
         '-I', os.path.join(GIT, 'compat', 'regex'), '-I', GIT,
         '-D', '__STDC_VERSION__=199901L', '-D', '__GNUC__=5', '-D', '_WIN32=1',
         '-D', 'REG_STARTEND=1']

CASES = [
    ('git/builtin/clone.c', os.path.join(GIT, 'builtin', 'clone.c')),
    ('git/reftable/readwrite_test.c', os.path.join(GIT, 'reftable', 'readwrite_test.c')),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(REPO, 'qcc_zh_v2.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(REPO, a.cc)
    if not os.path.isfile(cc):
        print('SKIP（cc 缺失：%s）' % cc)
        return 0
    td = tempfile.mkdtemp(prefix='structaddr_')
    bad = skip = 0
    for name, src in CASES:
        if not os.path.isfile(src):
            print('SKIP %-32s（语料缺失）' % name)
            skip += 1
            continue
        lo, io_ = os.path.join(td, 'l.o'), os.path.join(td, 'i.o')
        e = dict(os.environ)
        e[_QCGEN] = 'legacy'
        r1 = subprocess.run([cc, src, '-c', '-o', lo] + FLAGS, capture_output=True, env=e)
        e[_QCGEN] = 'ir'
        r2 = subprocess.run([cc, src, '-c', '-o', io_] + FLAGS, capture_output=True, env=e)
        if r1.returncode or r2.returncode:
            print('FAIL %-32s COMPILE lg=%d ir=%d' % (name, r1.returncode, r2.returncode))
            bad += 1
            continue
        h1 = hashlib.sha256(open(lo, 'rb').read()).hexdigest()
        h2 = hashlib.sha256(open(io_, 'rb').read()).hexdigest()
        ok = h1 == h2
        if not ok:
            bad += 1
        print('%-4s %-32s LG=%s IR=%s' % ('PASS' if ok else 'FAIL', name, h1[:12], h2[:12]))
    print('判据结果: %s（失败 %d，跳过 %d）' % ('PASS' if bad == 0 else 'FAIL', bad, skip))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
