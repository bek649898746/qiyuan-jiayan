# -*- coding: utf-8 -*-
"""判据（红）：数组 typedef 的指针链 —— `typedef short JBLOCK[64]; typedef JBLOCK *JBLOCKROW;`
`typedef JBLOCKROW *JBLOCKARRAY; struct S { JBLOCKARRAY m; };` 的 `s.m[i]` 元素是 8B 指针。

现状（open，order 527）：
  · `s.m = row;` 只发 4 字节存（`mov dword [槽], eax`），字段本应是 8 字节指针；
  · `s.m[i]` 取**字段地址**（`lea 槽`）而不是载入字段值，步长 0x200（512）。
gcc 语义 = 8 字节存 + 8 字节载 + 步长 8（`_t/t35.c` 输出 `5 6`）。
本判据在修复前必须红（运行输出不是 `5 6`）。
"""
from qcc_codegen import ENV_VAR as _QCGEN
import argparse
import hashlib
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def norm(b):
    return b.decode('utf-8', 'replace').replace('\r\n', '\n').replace('\r', '\n').strip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(ROOT, 'qcc_zh_v2.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(ROOT, a.cc)
    out = os.path.join(ROOT, '_t', '_crit_array_typedef')
    os.makedirs(out, exist_ok=True)
    base = dict(os.environ)
    base[_QCGEN] = 'legacy'
    base['QCC_RT_PATH'] = os.path.join(ROOT, 'srclib', 'qcc_rt.c')
    ir = dict(base)
    ir[_QCGEN] = 'ir'
    bad = 0
    src = os.path.join(ROOT, '_t', 't35.c')
    lo = os.path.join(out, 't35.l.o')
    io_ = os.path.join(out, 't35.i.o')
    r1 = subprocess.run([cc, src, '-c', '-o', lo], capture_output=True, env=base)
    r2 = subprocess.run([cc, src, '-c', '-o', io_], capture_output=True, env=ir)
    if r1.returncode or r2.returncode:
        print('[FAIL] t35 编译失败 rc=%d/%d' % (r1.returncode, r2.returncode))
        return 1
    b1, b2 = open(lo, 'rb').read(), open(io_, 'rb').read()
    print('[info] t35 .o legacy %s / IR %s %s' % (
        hashlib.sha256(b1).hexdigest()[:8], hashlib.sha256(b2).hexdigest()[:8],
        'SAME' if b1 == b2 else 'DIFF'))
    el = os.path.join(out, 't35.l.exe')
    ei = os.path.join(out, 't35.i.exe')
    subprocess.run([cc, src, '-o', el], capture_output=True, env=base)
    subprocess.run([cc, src, '-o', ei], capture_output=True, env=ir)
    o1 = norm(subprocess.run([el], capture_output=True).stdout)
    o2 = norm(subprocess.run([ei], capture_output=True).stdout)
    if o1 != '5 6' or o2 != '5 6':
        print('[FAIL] t35 运行 legacy=%r IR=%r（gcc 应为 %r）' % (o1, o2, '5 6'))
        bad = 1
    else:
        print('[PASS] t35 运行 legacy == IR == gcc（%r）' % o1)
    return bad


if __name__ == '__main__':
    sys.exit(main())
