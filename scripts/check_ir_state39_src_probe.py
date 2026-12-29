# -*- coding: utf-8 -*-
"""判据：态 39（≤8B 构值整块拷贝）重放补「源地址探测」（刀2310）

病灶：legacy 在构值整块拷贝的**尺寸判定**处（L39850）会 `内存地址(子1)` 探测发射
一次源地址（结果丢弃），位置在「重算 &目标」之前；IR 态39 只重放了两条目标链
（探测 + 真发射），少这条源链 ⟹ `libavformat/demux.c avformat_find_stream_info`
0x2504f 少 16 字节（legacy 两次 `lea+mov+add`，IR 只有一次）。

修法：legacy 产生方（L39850）把 `存探源[目标节点] = 1`；IR 态39 在两条目标链之间
按同一形式重发一次源地址（node 源走 `IR发节点` 免解口径，值引用走 `取帧址`）。

判据：
  1. `libavformat/demux.c` 双路 `.o` 整文件一致（修前 DIFF @0x2504f）。
  2. 回归守卫（均为含构值拷贝、既有 SAME 的文件，整文件一致）：
     mux / af_aresample / lua ldo / git reftable/merged / curl select /
     libjpeg jdmainct / libpng pngread。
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
    ('demux.c', os.path.join(FFROOT, 'libavformat', 'demux.c'), FF),
    ('mux.c', os.path.join(FFROOT, 'libavformat', 'mux.c'), FF),
    ('af_aresample.c', os.path.join(FFROOT, 'libavfilter', 'af_aresample.c'), FF),
    ('ldo.c', os.path.join(LUA, 'ldo.c'), ['-I', LUA]),
    ('merged.c', os.path.join(GIT, 'reftable', 'merged.c'), GITF),
    ('select.c', os.path.join(CURL, 'select.c'), CURLF),
    ('jdmainct.c', os.path.join(JPEG, 'jdmainct.c'), ['-I', JPEG]),
    ('pngread.c', os.path.join(PNG, 'pngread.c'), PNGF),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(ROOT, 'qcc_zh_v2.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(ROOT, a.cc)
    if not os.path.exists(cc):
        print('[错误] 找不到编译器: %s' % cc)
        return 2
    out = os.path.join(ROOT, '_t', '_crit_state39_src_probe')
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
