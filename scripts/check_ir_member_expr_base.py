# -*- coding: utf-8 -*-
"""表达式基成员写的类型推导回归（刀2109）。

判据：下列文件 legacy 与 IR 的 `.o` SHA256 相同 ——
  · `_t/nextaddr2.c`（最小复现：`(*last)->next = p` 与一个 `next@0x10` 的干扰结构体；
    原 legacy 走全类型扫描写错址 ⟹ 链表断裂，运行 a.next=0 / IR a.next=1）
  · `curl/formdata.c`（`AddHttpPost` 的 `(*last_post)->next = post`，−4）
  · `curl/url.c`、`curl/urlapi.c`（刀2108 回归守卫）
  · `lua/lcode.c`（成员写密集，防类型优先误伤）

用法：python scripts/check_ir_member_expr_base.py [--cc qcc_zh_v2.exe]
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
    ('_t/nextaddr2.c', os.path.join(REPO, '_t', 'nextaddr2.c'), []),
    ('curl/formdata.c', os.path.join(CURL, 'formdata.c'), FLAGS_CURL),
    ('curl/url.c', os.path.join(CURL, 'url.c'), FLAGS_CURL),
    ('curl/urlapi.c', os.path.join(CURL, 'urlapi.c'), FLAGS_CURL),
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
    td = tempfile.mkdtemp(prefix='exprbase_')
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
