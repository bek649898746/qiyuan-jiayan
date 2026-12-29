# -*- coding: utf-8 -*-
"""重定位表去重回归（刀2060）：git add-patch.c 两路 .o 全量 hash 相同。
用法：python scripts/check_ir_reloc_dedup.py [--cc qcc_zh_v2.exe]
"""
from qcc_codegen import ENV_VAR as _QCGEN
import argparse
import hashlib
import os
import subprocess
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = r'C:\Users\Administrator\Desktop\git-2.45.2\add-patch.c'
FLAGS = ['-I', os.path.join(r'C:\Users\Administrator\Desktop\qiyuan-jiayan', 'compat_prelude.h'),
         '-I', r'C:\Users\Administrator\Desktop\git-2.45.2\compat\regex',
         '-I', r'C:\Users\Administrator\Desktop\git-2.45.2',
         '-D', '__STDC_VERSION__=199901L', '-D', '__GNUC__=5', '-D', '_WIN32=1',
         '-D', 'REG_STARTEND=1']


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(REPO, 'qcc_zh_v2.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(REPO, a.cc)
    if not os.path.isfile(cc) or not os.path.isfile(SRC):
        print('SKIP（cc 或语料缺失）')
        return 0
    td = tempfile.mkdtemp(prefix='relocdedup_')
    lo, io_ = os.path.join(td, 'l.o'), os.path.join(td, 'i.o')
    e = dict(os.environ)
    e[_QCGEN] = 'legacy'
    r1 = subprocess.run([cc, SRC, '-c', '-o', lo] + FLAGS, capture_output=True, env=e)
    e[_QCGEN] = 'ir'
    r2 = subprocess.run([cc, SRC, '-c', '-o', io_] + FLAGS, capture_output=True, env=e)
    if r1.returncode or r2.returncode:
        print('COMPILE FAIL lg=%d ir=%d' % (r1.returncode, r2.returncode))
        return 1
    h1 = hashlib.sha256(open(lo, 'rb').read()).hexdigest()
    h2 = hashlib.sha256(open(io_, 'rb').read()).hexdigest()
    s1, s2 = os.path.getsize(lo), os.path.getsize(io_)
    ok = h1 == h2
    print('add-patch.c  %s  LG=%s(%d) IR=%s(%d)' % ('PASS' if ok else 'FAIL', h1[:16], s1, h2[:16], s2))
    print('判据结果: %s' % ('PASS' if ok else 'FAIL'))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
