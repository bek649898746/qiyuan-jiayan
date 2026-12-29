# -*- coding: utf-8 -*-
"""增减/前置增减 字节捕获泄漏回归（刀2107）。

判据：下列文件 legacy 与 IR 的 `.o` SHA256 相同 ——
  · `curl/urlapi.c`（`ipv6_parse`：前置增减节点子0=-9 早退，原不关 `增减捕获`
    ⟹ 后续语句字节被吞，三条语句整段消失，−148）
  · `lua/lvm.c`（大量正常 `++/--` 捕获回放，防泄漏修复误伤）
  · `lua/lcode.c`（同上）
  · `curl/cookie.c`（刀2106 回归守卫）

用法：python scripts/check_ir_capture_abandon.py [--cc qcc_zh_v2.exe]
"""
from qcc_codegen import ENV_VAR as _QCGEN
import argparse
import hashlib
import os
import subprocess
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CORPUS = r'D:\qiyuan_home\corpus'
CURL = os.path.join(CORPUS, 'curl-curl-8_9_1', 'lib')
LUA = os.path.join(CORPUS, 'lua-5.4.7')

FLAGS_CURL = ['-I', os.path.join(CORPUS, 'curl_compat.h'),
              '-D', '_WIN32=1', '-D', '__MINGW32__=1', '-D', '__GNUC__=5',
              '-D', 'BUILDING_LIBCURL=1', '-D', 'CURL_DISABLE_LDAP=1', '-D', 'CURL_DISABLE_LDAPS=1']
FLAGS_LUA = ['-I', LUA]

CASES = [
    ('curl/urlapi.c', os.path.join(CURL, 'urlapi.c'), FLAGS_CURL),
    ('curl/cookie.c', os.path.join(CURL, 'cookie.c'), FLAGS_CURL),
    ('lua/lvm.c', os.path.join(LUA, 'lvm.c'), FLAGS_LUA),
    ('lua/lcode.c', os.path.join(LUA, 'lcode.c'), FLAGS_LUA),
]


def h(p):
    return hashlib.sha256(open(p, 'rb').read()).hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(REPO, 'qcc_zh_v2.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(REPO, a.cc)
    if not os.path.isfile(cc):
        print('SKIP（cc 缺失：%s）' % cc)
        return 0
    td = tempfile.mkdtemp(prefix='capture_')
    bad = skip = 0
    for name, src, flags in CASES:
        if not os.path.isfile(src):
            print('SKIP %-24s（语料缺失）' % name)
            skip += 1
            continue
        lo, iob = os.path.join(td, 'l.o'), os.path.join(td, 'i.o')
        e = dict(os.environ)
        e[_QCGEN] = 'legacy'
        r1 = subprocess.run([cc, src, '-c', '-o', lo] + flags, capture_output=True, env=e)
        e[_QCGEN] = 'ir'
        r2 = subprocess.run([cc, src, '-c', '-o', iob] + flags, capture_output=True, env=e)
        if r1.returncode or r2.returncode:
            print('FAIL %-24s COMPILE lg=%d ir=%d' % (name, r1.returncode, r2.returncode))
            bad += 1
            continue
        ok = h(lo) == h(iob)
        if not ok:
            bad += 1
        print('%-4s %-24s LG=%s IR=%s' % ('PASS' if ok else 'FAIL', name, h(lo)[:12], h(iob)[:12]))
    print('判据结果: %s（失败 %d，跳过 %d）' % ('PASS' if bad == 0 else 'FAIL', bad, skip))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
