# -*- coding: utf-8 -*-
"""判据：刀2170/2171 的定向闭环（两路 -c，整 .o SHA256 相同）。

用法: python scripts/check_ir_corpus_fixes_2170_2171.py [--cc qcc_zh_v2.exe]

覆盖：
  _t/k2170.c                  浮点数组元素写的浮点临时；指针数组走整数存（刀2170）
  _t/k2171.c                  素系（大结构体按值参数）浮点成员读（刀2171）
  libavfilter/af_haas.c       刀2170（局部 double 数组元素写）
  libavfilter/af_headphone.c  刀2170 零回归守卫（float *buffer[] 指针数组 = 整数存）
  libavfilter/asrc_sine.c     刀2171 零回归守卫（同一节点 float + 指针双读）
  libavfilter/af_astats.c     同上
  libavformat/dashenc.c       同上
"""
from qcc_codegen import ENV_VAR as _QCGEN
import argparse
import hashlib
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FFROOT = r'D:\qiyuan_home\corpus\FFmpeg-n6.1.1'
FF_FLAGS = ['-I', os.path.join(FFROOT, '..', 'ffmpeg_compat.h'), '-D', '_WIN32=1', '-D', 'HAVE_AV_CONFIG_H=1']

CASES = [
    ('_t/k2170.c', [], 'knife2170 k2170'),
    ('_t/k2171.c', [], 'knife2171 k2171'),
    ('libavfilter/af_haas.c', FF_FLAGS, 'knife2170 af_haas'),
    ('libavfilter/af_headphone.c', FF_FLAGS, 'knife2170 af_headphone'),
    ('libavfilter/asrc_sine.c', FF_FLAGS, 'knife2171 asrc_sine'),
    ('libavfilter/af_astats.c', FF_FLAGS, 'knife2171 af_astats'),
    ('libavformat/dashenc.c', FF_FLAGS, 'knife2171 dashenc'),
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
    tmp = os.path.join(os.environ.get('TEMP', r'C:\Windows\Temp'), 'qccfix_2170')
    os.makedirs(tmp, exist_ok=True)
    bad = 0
    for rel, flags, label in CASES:
        if rel.startswith('libav'):
            src = os.path.join(FFROOT, rel)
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
    print('=== check_ir_corpus_fixes_2170_2171: %s (bad=%d) ===' % ('PASS' if bad == 0 else 'FAIL', bad))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
