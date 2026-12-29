# -*- coding: utf-8 -*-
"""判据：刀2178 家族的定向闭环（两路 -c，整 .o SHA256 相同）。

用法: python scripts/check_ir_corpus_fixes_2178.py [--cc qcc_zh_v2.exe]

覆盖：
  _t/ptrstruct.c   指针变量基的结构体数组元素拷贝（`vtop[i] = vtop[i+1]`，48B；gcc 金标准）
  curl/progress.c  成员基结构体数组元素拷贝（回归守护）
  ffmpeg/vf_addroi.c  值引用源 + 态34 让位（回归守护）
  git/builtin/cat-file.c  态32 让位（回归守护）
"""
from qcc_codegen import ENV_VAR as _QCGEN
import argparse
import hashlib
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CURLROOT = r'D:\qiyuan_home\corpus\curl-curl-8_9_1\lib'
CURL_FLAGS = ['-I', r'D:\qiyuan_home\corpus\curl_compat.h', '-D', '_WIN32=1', '-D', '__MINGW32__=1',
              '-D', '__GNUC__=5', '-D', 'BUILDING_LIBCURL=1', '-D', 'CURL_DISABLE_LDAP=1',
              '-D', 'CURL_DISABLE_LDAPS=1']
GITROOT = r'C:\Users\Administrator\Desktop\git-2.45.2'
GIT_FLAGS = ['-I', os.path.join(ROOT, 'compat_prelude.h'), '-I', os.path.join(GITROOT, 'compat', 'regex'),
             '-I', GITROOT, '-D', '__STDC_VERSION__=199901L', '-D', '__GNUC__=5', '-D', '_WIN32=1',
             '-D', 'REG_STARTEND=1']
FFROOT = r'D:\qiyuan_home\corpus\FFmpeg-n6.1.1'
FF_FLAGS = ['-I', r'D:\qiyuan_home\corpus\ffmpeg_compat.h', '-D', '_WIN32=1', '-D', 'HAVE_AV_CONFIG_H=1']

CASES = [
    ('_t/ptrstruct.c', [], 'knife2178 ptrstruct'),
    ('progress.c', CURL_FLAGS, 'knife2178 progress'),
    ('vf_addroi.c', FF_FLAGS, 'knife2178 vf_addroi'),
    ('cat-file.c', GIT_FLAGS, 'knife2178 cat-file'),
]


def build(cc, src, out, env, flags):
    return subprocess.run([cc, src, '-c', '-o', out] + flags, capture_output=True, env=env)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(ROOT, 'qcc_zh_v2.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(ROOT, a.cc)
    if not os.path.exists(cc):
        print('[环境] 找不到编译器: %s' % cc)
        return 2
    base = dict(os.environ)
    base[_QCGEN] = 'legacy'
    base['QCC_RT_PATH'] = os.path.join(ROOT, 'srclib', 'qcc_rt.c')
    for k in [k for k in base if k.startswith('QCC_DBG') or k == 'QCC_DUMP']:
        base.pop(k, None)
    tmp = os.path.join(os.environ.get('TEMP', r'C:\Windows\Temp'), 'qccfix_2178')
    os.makedirs(tmp, exist_ok=True)
    bad = 0
    for rel, flags, label in CASES:
        if rel.startswith('progress'):
            src = os.path.join(CURLROOT, rel)
        elif rel.startswith('vf_addroi'):
            src = os.path.join(FFROOT, 'libavfilter', rel)
        elif rel.startswith('cat-file'):
            src = os.path.join(GITROOT, 'builtin', rel)
        else:
            src = rel if os.path.isabs(rel) else os.path.join(ROOT, rel)
        if not os.path.exists(src):
            print('[MISS] %s (源不存在: %s)' % (label, src))
            bad += 1
            continue
        lo = os.path.join(tmp, 'a.o')
        io_ = os.path.join(tmp, 'b.o')
        r1 = build(cc, src, lo, base, flags)
        env2 = dict(base)
        env2[_QCGEN] = 'ir'
        r2 = build(cc, src, io_, env2, flags)
        if r1.returncode or r2.returncode:
            print('[FAIL] %-24s rc=%d/%d' % (label, r1.returncode, r2.returncode))
            bad += 1
            continue
        h1 = hashlib.sha256(open(lo, 'rb').read()).hexdigest()
        h2 = hashlib.sha256(open(io_, 'rb').read()).hexdigest()
        ok = h1 == h2
        print('[%s] %-24s %s/%s' % ('PASS' if ok else 'FAIL', label, h1[:8], h2[:8]))
        if not ok:
            bad += 1
    print('=== check_ir_corpus_fixes_2178: %s (bad=%d) ===' % ('PASS' if bad == 0 else 'FAIL', bad))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
