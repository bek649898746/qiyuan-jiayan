# -*- coding: utf-8 -*-
"""成员基结构体数组元素整体赋值（存态 41）回归（刀2102）。

判据：下列文件 legacy 与 IR 的 **.o 全量 SHA256 相同** ——
  · `curl/progress.c`（`p->speeder_time[nowindex] = now;`，struct curltime 8B，
    成员基数组元素走 `深利(8)` 整块拷贝）
  · `curl/speedcheck.c`（同文件的成员基结构体字段赋值走态 39，不得被态 41 抢走）
  · `curl/cf-socket.c`（箭头成员链元素写，保持原路径）

用法：python scripts/check_ir_struct_arr_elem.py [--cc qcc_zh_v2.exe]
"""
from qcc_codegen import ENV_VAR as _QCGEN
import argparse
import hashlib
import os
import subprocess
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CURL = r'D:\qiyuan_home\corpus\curl-curl-8_9_1\lib'

FLAGS = ['-I', r'D:\qiyuan_home\corpus\curl_compat.h',
         '-D', '_WIN32=1', '-D', '__MINGW32__=1', '-D', '__GNUC__=5',
         '-D', 'BUILDING_LIBCURL=1', '-D', 'CURL_DISABLE_LDAP=1', '-D', 'CURL_DISABLE_LDAPS=1']

CASES = [
    ('curl/progress.c', os.path.join(CURL, 'progress.c')),
    ('curl/speedcheck.c', os.path.join(CURL, 'speedcheck.c')),
    ('curl/cf-socket.c', os.path.join(CURL, 'cf-socket.c')),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(REPO, 'qcc_zh_v2.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(REPO, a.cc)
    if not os.path.isfile(cc):
        print('SKIP（cc 缺失：%s）' % cc)
        return 0
    td = tempfile.mkdtemp(prefix='structarr_')
    bad = skip = 0
    for name, src in CASES:
        if not os.path.isfile(src):
            print('SKIP %-24s（语料缺失）' % name)
            skip += 1
            continue
        lo, iob = os.path.join(td, 'l.o'), os.path.join(td, 'i.o')
        e = dict(os.environ)
        e[_QCGEN] = 'legacy'
        r1 = subprocess.run([cc, src, '-c', '-o', lo] + FLAGS, capture_output=True, env=e)
        e[_QCGEN] = 'ir'
        r2 = subprocess.run([cc, src, '-c', '-o', iob] + FLAGS, capture_output=True, env=e)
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
