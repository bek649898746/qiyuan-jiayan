# -*- coding: utf-8 -*-
"""判据：数组字段 + 双精度的「元素 0 死载」重放（刀2311）

病灶：`s->yule_coeff_a = freqinfos[i].AYule;`（`AYule` 是 `double[11]` 数组字段）。
legacy 的成员读在 `域尺寸>4 || 域尺寸==0 || 末凶一` 支里，对双精度字段再发一条
`发浮读字段(数,0)` = `movsd xmm0,[rax]`（结果丢弃，rax 仍是字段地址）—— L41549。
IR 的态14 地址支（免解=1）只发地址链 ⟹ 少这条 `movsd`（af_replaygain config_input 0x4dca）。

修法：legacy 产生方（同一条 L41549，`末凶一 && 终捌`）落 `存浮死[节点]=1`；
IR 成员读（`s2 == 1` 态14）的免解收尾按快照补发 `movsd`（地址仍在 rax）。

判据：
  1. `libavfilter/af_replaygain.c` 与 `libavfilter/vsrc_mandelbrot.c` 双路 `.o` 整文件一致。
  2. 回归守卫（既有 SAME、含成员读/数组字段路径，整文件一致）：
     af_aresample / lua lapi / libjpeg jcdctmgr / redis sha1 / curl select /
     git reftable/refname / libpng pngset。
"""
from qcc_codegen import ENV_VAR as _QCGEN
import argparse
import hashlib
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
C = r'D:\qiyuan_home\corpus'
FF = ['-I', os.path.join(C, 'ffmpeg_compat.h'), '-D', '_WIN32=1', '-D', 'HAVE_AV_CONFIG_H=1']
FFROOT = os.path.join(C, 'FFmpeg-n6.1.1')
LUA = os.path.join(C, 'lua-5.4.7')
JPEG = os.path.join(C, 'libjpeg-turbo-3.0.3')
REDIS = os.path.join(C, r'redis-7.2.5\src')
REDISF = ['-I', os.path.join(C, 'redis_compat.h'), '-I', REDIS, '-D', 'BYTE_ORDER=1234',
          '-D', 'LITTLE_ENDIAN=1234', '-D', 'BIG_ENDIAN=4321',
          '-D', '__ATOMIC_RELAXED=0', '-D', '__ATOMIC_SEQ_CST=5']
CURL = os.path.join(C, r'curl-curl-8_9_1\lib')
CURLF = ['-I', os.path.join(C, 'curl_compat.h'), '-D', '_WIN32=1', '-D', '__MINGW32__=1',
         '-D', '__GNUC__=5']
GIT = r'C:\Users\Administrator\Desktop\git-2.45.2'
GITF = ['-I', os.path.join(ROOT, 'compat_prelude.h'), '-I', os.path.join(GIT, r'compat\regex'),
        '-I', GIT, '-D', '__STDC_VERSION__=199901L', '-D', '__GNUC__=5',
        '-D', '_WIN32=1', '-D', 'REG_STARTEND=1']
PNG = os.path.join(C, 'libpng-1.6.43')
PNGF = ['-I', os.path.join(C, 'png_compat.h'), '-I', PNG, '-I', os.path.join(C, 'zlib-1.3.1')]

TARGETS = [
    ('af_replaygain.c', os.path.join(FFROOT, 'libavfilter', 'af_replaygain.c'), FF),
    ('vsrc_mandelbrot.c', os.path.join(FFROOT, 'libavfilter', 'vsrc_mandelbrot.c'), FF),
    ('af_aresample.c', os.path.join(FFROOT, 'libavfilter', 'af_aresample.c'), FF),
    ('lapi.c', os.path.join(LUA, 'lapi.c'), ['-I', LUA]),
    ('jcdctmgr.c', os.path.join(JPEG, 'jcdctmgr.c'), ['-I', JPEG]),
    ('sha1.c', os.path.join(REDIS, 'sha1.c'), REDISF),
    ('select.c', os.path.join(CURL, 'select.c'), CURLF),
    ('refname.c', os.path.join(GIT, 'reftable', 'refname.c'), GITF),
    ('pngset.c', os.path.join(PNG, 'pngset.c'), PNGF),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(ROOT, 'qcc_zh_v2.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(ROOT, a.cc)
    if not os.path.exists(cc):
        print('[错误] 找不到编译器: %s' % cc)
        return 2
    out = os.path.join(ROOT, '_t', '_crit_arrayfield_double_deadload')
    os.makedirs(out, exist_ok=True)
    base = dict(os.environ)
    base[_QCGEN] = 'legacy'
    base['QCC_RT_PATH'] = os.path.join(ROOT, 'srclib', 'qcc_rt.c')
    for k in [k for k in base if k.startswith('QCC_DBG') or k == 'QCC_DUMP']:
        base.pop(k, None)
    ir = dict(base)
    ir[_QCGEN] = 'ir'
    bad = 0
    for fn, src, flags in TARGETS:
        if not os.path.exists(src):
            print('[错误] 找不到 %s' % src)
            bad = 1
            continue
        flo = os.path.join(out, fn + '.l.o')
        fio = os.path.join(out, fn + '.i.o')
        r1 = subprocess.run([cc, src, '-c', '-o', flo] + flags, capture_output=True, env=base)
        r2 = subprocess.run([cc, src, '-c', '-o', fio] + flags, capture_output=True, env=ir)
        if r1.returncode or r2.returncode:
            print('[FAIL] %s 编译失败 rc=%d/%d' % (fn, r1.returncode, r2.returncode))
            bad = 1
            continue
        b1, b2 = open(flo, 'rb').read(), open(fio, 'rb').read()
        if b1 != b2:
            print('[FAIL] %s .o 不一致 legacy %d B (%s) / IR %d B (%s)' % (
                fn, len(b1), hashlib.sha256(b1).hexdigest()[:8],
                len(b2), hashlib.sha256(b2).hexdigest()[:8]))
            bad = 1
        else:
            print('[PASS] %s .o 整文件一致 (%d B, %s)' % (
                fn, len(b1), hashlib.sha256(b1).hexdigest()[:8]))
    return bad


if __name__ == '__main__':
    sys.exit(main())
