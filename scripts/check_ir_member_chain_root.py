# -*- coding: utf-8 -*-
"""写目标链的根变量回溯回归（刀2108）。

判据：下列文件 legacy 与 IR 的 `.o` SHA256 相同 ——
  · `curl/url.c`（`prune_dead_connections`：`data->state.conn_cache->last_cleanup = now`
    是**三级**箭头链，原「基的基是变量」门让基偏/链级数全未登记 ⟹ 态39 回放
    发 `lea [rbp+0]` 且只解一层，−32）
  · `curl/urlapi.c`、`curl/cookie.c`、`curl/progress.c`、`curl/speedcheck.c`、
    `curl/cfilters.c`（刀2102–2107 回归守卫，同属写目标链/结构体拷贝族）
  · `lua/lvm.c`、`lua/lcode.c`（成员链写密集，防根回溯误伤）

用法：python scripts/check_ir_member_chain_root.py [--cc qcc_zh_v2.exe]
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
    ('curl/url.c', os.path.join(CURL, 'url.c'), FLAGS_CURL),
    ('curl/urlapi.c', os.path.join(CURL, 'urlapi.c'), FLAGS_CURL),
    ('curl/cookie.c', os.path.join(CURL, 'cookie.c'), FLAGS_CURL),
    ('curl/progress.c', os.path.join(CURL, 'progress.c'), FLAGS_CURL),
    ('curl/speedcheck.c', os.path.join(CURL, 'speedcheck.c'), FLAGS_CURL),
    ('curl/cfilters.c', os.path.join(CURL, 'cfilters.c'), FLAGS_CURL),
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
    td = tempfile.mkdtemp(prefix='chainroot_')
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
