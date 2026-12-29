# -*- coding: utf-8 -*-
"""结构体返回调用作拷贝源（刀2105）回归。

判据：下列文件 legacy 与 IR 的 **.o 全量 SHA256 相同** ——
  · `_t/sret8d.c`（8 字节构值返回调用 → 成员链字段赋值；最小复现：
    `data->conn->keepalive = Curl_now();`，赋值在 if 块内 ⟹ 走抽存回放 + 态 39）
  · `curl/cfilters.c`（真实语料同形，Curl_conn_connect）
  · `curl/progress.c`（态 39 + 变量源，防回归）
  · `curl/speedcheck.c`（态 39 变量/值引用源，防回归）

用法：python scripts/check_ir_sret8_copy.py [--cc qcc_zh_v2.exe]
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

FLAGS_CURL = ['-I', os.path.join(CORPUS, 'curl_compat.h'),
              '-D', '_WIN32=1', '-D', '__MINGW32__=1', '-D', '__GNUC__=5',
              '-D', 'BUILDING_LIBCURL=1', '-D', 'CURL_DISABLE_LDAP=1', '-D', 'CURL_DISABLE_LDAPS=1']

CASES = [
    ('_t/sret8d.c', os.path.join(REPO, '_t', 'sret8d.c'), []),
    ('curl/cfilters.c', os.path.join(CURL, 'cfilters.c'), FLAGS_CURL),
    ('curl/progress.c', os.path.join(CURL, 'progress.c'), FLAGS_CURL),
    ('curl/speedcheck.c', os.path.join(CURL, 'speedcheck.c'), FLAGS_CURL),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(REPO, 'qcc_zh_v2.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(REPO, a.cc)
    if not os.path.isfile(cc):
        print('SKIP（cc 缺失：%s）' % cc)
        return 0
    td = tempfile.mkdtemp(prefix='sret8_')
    bad = skip = 0
    for name, src, flags in CASES:
        if not os.path.isfile(src):
            print('SKIP %-24s（缺文件）' % name)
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
        h1 = hashlib.sha256(open(lo, 'rb').read()).hexdigest()
        h2 = hashlib.sha256(open(iob, 'rb').read()).hexdigest()
        ok = h1 == h2
        if not ok:
            bad += 1
        print('%-4s %-24s LG=%s IR=%s' % ('PASS' if ok else 'FAIL', name, h1[:12], h2[:12]))
    print('判据结果: %s（失败 %d，跳过 %d）' % ('PASS' if bad == 0 else 'FAIL', bad, skip))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
