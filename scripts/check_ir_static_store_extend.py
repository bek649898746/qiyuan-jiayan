# -*- coding: utf-8 -*-
"""静态目标写的扩展回归（刀2110）。

判据：下列文件 legacy 与 IR 的 `.o` SHA256 相同 ——
  · `git/sh-i18n--envsubst.c`（`all_variables = 0` 静态 2 字节写缺 `零扩展字 eax,ax`；
    `buflen = 0` 静态 8 字节写缺 `movsxd rax,eax`，两处各 −3）
  · `_t/stext.c`（静态 2/8 字节写的宽/窄组合最小用例）
  · `curl/url.c`、`lua/lcode.c`（回归守卫）

用法：python scripts/check_ir_static_store_extend.py [--cc qcc_zh_v2.exe]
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
GIT = os.environ.get('GIT_SRC') or r'C:\Users\Administrator\Desktop\git-2.45.2'
CURL = os.path.join(CORPUS, 'curl-curl-8_9_1', 'lib')
LUA = os.path.join(CORPUS, 'lua-5.4.7')

FLAGS_GIT = ['-I', os.path.join(REPO, 'compat_prelude.h'), '-I', os.path.join(GIT, 'compat', 'regex'),
             '-I', GIT, '-D', '__STDC_VERSION__=199901L', '-D', '__GNUC__=5',
             '-D', '_WIN32=1', '-D', 'REG_STARTEND=1']
FLAGS_CURL = ['-I', os.path.join(CORPUS, 'curl_compat.h'),
              '-D', '_WIN32=1', '-D', '__MINGW32__=1', '-D', '__GNUC__=5',
              '-D', 'BUILDING_LIBCURL=1', '-D', 'CURL_DISABLE_LDAP=1', '-D', 'CURL_DISABLE_LDAPS=1']
FLAGS_LUA = ['-I', LUA]

CASES = [
    ('git/sh-i18n--envsubst.c', os.path.join(GIT, 'sh-i18n--envsubst.c'), FLAGS_GIT),
    ('_t/stext.c', os.path.join(REPO, '_t', 'stext.c'), []),
    ('curl/url.c', os.path.join(CURL, 'url.c'), FLAGS_CURL),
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
    td = tempfile.mkdtemp(prefix='stext_')
    bad = skip = 0
    for name, src, flags in CASES:
        if not os.path.isfile(src):
            print('SKIP %-26s（语料缺失）' % name)
            skip += 1
            continue
        lo, iob = os.path.join(td, 'l.o'), os.path.join(td, 'i.o')
        e = dict(os.environ)
        e[_QCGEN] = 'legacy'
        r1 = subprocess.run([cc, src, '-c', '-o', lo] + flags, capture_output=True, env=e)
        e[_QCGEN] = 'ir'
        r2 = subprocess.run([cc, src, '-c', '-o', iob] + flags, capture_output=True, env=e)
        if r1.returncode or r2.returncode:
            print('FAIL %-26s COMPILE lg=%d ir=%d' % (name, r1.returncode, r2.returncode))
            bad += 1
            continue
        ok = h(lo) == h(iob)
        if not ok:
            bad += 1
        print('%-4s %-26s LG=%s IR=%s' % ('PASS' if ok else 'FAIL', name, h(lo)[:12], h(iob)[:12]))
    print('判据结果: %s（失败 %d，跳过 %d）' % ('PASS' if bad == 0 else 'FAIL', bad, skip))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
