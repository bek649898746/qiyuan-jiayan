# -*- coding: utf-8 -*-
"""重跑实参压栈宽度回归（刀2061d）。

判据：下列文件 legacy 与 IR 的 **.o 全量 SHA256 相同** ——
  · `_t/red_blame.c`（最小复现，秒级）
  · `curl/http.c`
  · `git/date.c` · `git/builtin/fsmonitor--daemon.c` · `git/refs/debug.c`
  · ffmpeg `libavfilter/vf_addroi.c`（16 个转 SAME 的代表）

用法：python scripts/check_ir_rerun_argwidth.py [--cc qcc_zh_v2.exe] [--only 名称]
"""
from qcc_codegen import ENV_VAR as _QCGEN
import argparse
import hashlib
import os
import subprocess
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GIT = r'C:\Users\Administrator\Desktop\git-2.45.2'
FF = os.path.join(r'D:\qiyuan_home\corpus', 'FFmpeg-n6.1.1')
CURL = os.path.join(r'D:\qiyuan_home\corpus', 'curl-curl-8_9_1')

GIT_FLAGS = ['-I', os.path.join(REPO, 'compat_prelude.h'),
             '-I', os.path.join(GIT, 'compat', 'regex'), '-I', GIT,
             '-D', '__STDC_VERSION__=199901L', '-D', '__GNUC__=5', '-D', '_WIN32=1',
             '-D', 'REG_STARTEND=1']
CURL_FLAGS = ['-I', os.path.join(r'D:\qiyuan_home\corpus', 'curl_compat.h'),
              '-D', '_WIN32=1', '-D', '__MINGW32__=1', '-D', '__GNUC__=5',
              '-D', 'BUILDING_LIBCURL=1', '-D', 'CURL_DISABLE_LDAP=1', '-D', 'CURL_DISABLE_LDAPS=1']
FF_FLAGS = ['-I', os.path.join(os.path.dirname(FF), 'ffmpeg_compat.h'),
            '-I', FF, '-D', '_WIN32=1']

CASES = [
    ('red_blame', os.path.join(REPO, '_t', 'red_blame.c'), []),
    ('curl/http.c', os.path.join(CURL, 'lib', 'http.c'), CURL_FLAGS),
    ('git/date.c', os.path.join(GIT, 'date.c'), GIT_FLAGS),
    ('git/builtin/fsmonitor--daemon.c', os.path.join(GIT, 'builtin', 'fsmonitor--daemon.c'), GIT_FLAGS),
    ('git/refs/debug.c', os.path.join(GIT, 'refs', 'debug.c'), GIT_FLAGS),
    ('ffmpeg/vf_addroi.c', os.path.join(FF, 'libavfilter', 'vf_addroi.c'), FF_FLAGS),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(REPO, 'qcc_zh_v2.exe'))
    ap.add_argument('--only', default='')
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(REPO, a.cc)
    if not os.path.isfile(cc):
        print('SKIP（cc 缺失：%s）' % cc)
        return 0
    td = tempfile.mkdtemp(prefix='argwidth_')
    bad = skip = 0
    for name, src, flags in CASES:
        if a.only and a.only not in name:
            continue
        if not os.path.isfile(src):
            print('SKIP %-34s（语料缺失）' % name)
            skip += 1
            continue
        lo = os.path.join(td, 'l.o')
        io_ = os.path.join(td, 'i.o')
        e = dict(os.environ)
        e[_QCGEN] = 'legacy'
        r1 = subprocess.run([cc, src, '-c', '-o', lo] + flags, capture_output=True, env=e)
        e[_QCGEN] = 'ir'
        r2 = subprocess.run([cc, src, '-c', '-o', io_] + flags, capture_output=True, env=e)
        if r1.returncode or r2.returncode:
            print('FAIL %-34s COMPILE lg=%d ir=%d' % (name, r1.returncode, r2.returncode))
            bad += 1
            continue
        h1 = hashlib.sha256(open(lo, 'rb').read()).hexdigest()
        h2 = hashlib.sha256(open(io_, 'rb').read()).hexdigest()
        ok = h1 == h2
        if not ok:
            bad += 1
        print('%-4s %-34s LG=%s IR=%s' % ('PASS' if ok else 'FAIL', name, h1[:12], h2[:12]))
    print('判据结果: %s（失败 %d，跳过 %d）' % ('PASS' if bad == 0 else 'FAIL', bad, skip))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
