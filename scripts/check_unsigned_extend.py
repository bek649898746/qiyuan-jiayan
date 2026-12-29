# -*- coding: utf-8 -*-
"""`unsigned int` / `unsigned long` 的符号性未落表 —— 缺陷复现判据（刀2057 侦察）。

现状（红）：`变量表[].无符号标` 的**所有**赋值点都是硬编码 0，而 `变量是否无符号()`
直接读该字段 ⟹ 32/64 位无符号变量一律被当作有符号 ⟹ 64 位转型/实参准备补 `movslq`
（符号扩展）而非零扩展。

载体：`turbojpeg.c` 的 `tj3Transform(..., (size_t)jpegSize, ...)` ——
`unsigned long jpegSize` 的 `(size_t)` 转型，IR 比 legacy 多一条 `movslq`（+6 字节，
且 `jpegSize >= 0x80000000` 时是真错码）。

判据：两路 `-c` 的 `.text` 必须相同（当前 DIFF ⟹ rc=1，缺陷仍在）。
用法：python scripts/check_unsigned_extend.py [--cc qcc_zh_v2.exe]
"""
from qcc_codegen import ENV_VAR as _QCGEN
import argparse
import os
import struct
import subprocess
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIBJPEG = r'D:\qiyuan_home\corpus\libjpeg-turbo-3.0.3'

MINI = r'''typedef unsigned long size_t;
typedef unsigned long ulong_t;
extern int sink(size_t a, size_t b);
int probe(ulong_t n, int extra)
{
    return sink((size_t)n, (size_t)extra);
}
int main(void) { return probe(1, 2); }
'''


def text_of(p):
    d = open(p, 'rb').read()
    if len(d) < 20:
        return None
    nsec = struct.unpack_from('<H', d, 2)[0]
    optsz = struct.unpack_from('<H', d, 16)[0]
    off = 20 + optsz
    for i in range(nsec):
        b = off + i * 40
        if d[b:b+8].rstrip(b'\x00') == b'.text':
            rawsz, rawptr = struct.unpack_from('<II', d, b + 16)
            return d[rawptr:rawptr+rawsz]
    return None


def two_way(cc, src, flags, td, tag):
    lo, io_ = os.path.join(td, tag + '_l.o'), os.path.join(td, tag + '_i.o')
    env = dict(os.environ)
    env[_QCGEN] = 'legacy'
    r1 = subprocess.run([cc, src, '-c', '-o', lo] + flags, capture_output=True, env=env)
    env[_QCGEN] = 'ir'
    r2 = subprocess.run([cc, src, '-c', '-o', io_] + flags, capture_output=True, env=env)
    if r1.returncode != 0 or r2.returncode != 0:
        return False, 'COMPILE FAIL lg=%d ir=%d' % (r1.returncode, r2.returncode)
    a, b = text_of(lo), text_of(io_)
    if a is None or b is None:
        return False, 'NO .text'
    if a == b:
        return True, 'SAME .text=%d' % len(a)
    f = next((i for i in range(min(len(a), len(b))) if a[i] != b[i]), min(len(a), len(b)))
    return False, 'DIFF LG=%d IR=%d delta=%+d first=%d' % (len(a), len(b), len(b) - len(a), f)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(REPO, 'qcc_zh_v2.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(REPO, a.cc)
    td = tempfile.mkdtemp(prefix='unsigned_ext_')
    fails = 0

    mini = os.path.join(td, 'mini.c')
    open(mini, 'w', encoding='utf-8').write(MINI)
    ok, msg = two_way(cc, mini, [], td, 'mini')
    print('[%s] 最小复现 (size_t)n 实参: %s' % ('PASS' if ok else 'FAIL', msg))
    if not ok:
        fails += 1

    real = os.path.join(LIBJPEG, 'turbojpeg.c')
    if os.path.isfile(real):
        ok, msg = two_way(cc, real, ['-I', LIBJPEG], td, 'turbojpeg')
        print('[%s] 语料 libjpeg/turbojpeg.c: %s' % ('PASS' if ok else 'FAIL', msg))
        if not ok:
            fails += 1
    else:
        print('[SKIP] 语料 turbojpeg.c 不存在')

    print('=== check_unsigned_extend: %s ===' % ('PASS' if fails == 0 else 'FAIL(%d)' % fails))
    return 0 if fails == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
