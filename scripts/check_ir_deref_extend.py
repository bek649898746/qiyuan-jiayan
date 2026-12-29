# -*- coding: utf-8 -*-
"""8 字节解引用写的 RHS 符号扩展回归（刀2059）。

病灶：`例_赋值` 的解引用写（`*(long*)p = v`，8 字节目标）对 RHS 的 8 字节扩展
只在 legacy **真发过** `movsxd` 时才有快照；而 `(long)done` 这类「转型后节点长标=1」
的站点两条 legacy 路径都不经过 `扩32` 的节点分支 ⟹ `值表扩`/`存扩` 为 0
⟹ IR 少一条 `movsxd`（负值高 32 位错，真错码）。

判据：两路 `-c` 的 `.text` 逐字节相同。
  真实文件：curl `lib/mprintf.c`（`formatf` 的 L1024 `*(long *)iptr->val.ptr = (long)done;`）

用法：python scripts/check_ir_deref_extend.py [--cc qcc_zh_v2.exe]
"""
from qcc_codegen import ENV_VAR as _QCGEN
import argparse
import os
import struct
import subprocess
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CORPUS = r'D:\qiyuan_home\corpus'
CURL_LIB = os.path.join(CORPUS, 'curl-curl-8_9_1', 'lib')
CURL_FLAGS = ['-I', os.path.join(CORPUS, 'curl_compat.h'),
              '-D', '_WIN32=1', '-D', '__MINGW32__=1', '-D', '__GNUC__=5',
              '-D', 'BUILDING_LIBCURL=1',
              '-D', 'CURL_DISABLE_LDAP=1', '-D', 'CURL_DISABLE_LDAPS=1']


def text_of(p):
    d = open(p, 'rb').read()
    if len(d) < 20:
        return None
    nsec = struct.unpack_from('<H', d, 2)[0]
    optsz = struct.unpack_from('<H', d, 16)[0]
    off = 20 + optsz
    for i in range(nsec):
        b = off + i * 40
        if d[b:b + 8].rstrip(b'\x00') == b'.text':
            rawsz, rawptr = struct.unpack_from('<II', d, b + 16)
            return d[rawptr:rawptr + rawsz]
    return None


def two_way(cc, src, flags, td, tag):
    lo, io_ = os.path.join(td, tag + '_l.o'), os.path.join(td, tag + '_i.o')
    env = dict(os.environ)
    env[_QCGEN] = 'legacy'
    r1 = subprocess.run([cc, src, '-c', '-o', lo] + flags, capture_output=True, env=env)
    env[_QCGEN] = 'ir'
    r2 = subprocess.run([cc, src, '-c', '-o', io_] + flags, capture_output=True, env=env)
    if r1.returncode != 0 or r2.returncode != 0:
        msg = (r1.stderr + r2.stderr).decode('gbk', 'replace')
        return False, 'COMPILE FAIL lg=%d ir=%d %s' % (r1.returncode, r2.returncode, msg.strip()[:160])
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
    if not os.path.isfile(cc):
        print('CC 不存在: %s' % cc)
        return 2
    td = tempfile.mkdtemp(prefix='derefext_')
    bad = 0
    src = os.path.join(CURL_LIB, 'mprintf.c')
    if not os.path.isfile(src):
        print('mprintf.c SKIP（语料缺失）')
        return 0
    ok, msg = two_way(cc, src, CURL_FLAGS, td, 'mprintf')
    print('%-10s %s  %s' % ('mprintf.c', 'PASS' if ok else 'FAIL', msg))
    if not ok:
        bad += 1
    print('判据结果: %s（失败 %d）' % ('PASS' if bad == 0 else 'FAIL', bad))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
