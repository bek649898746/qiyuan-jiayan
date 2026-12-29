# -*- coding: utf-8 -*-
"""判据：嵌套成员链 double 字段的「死 movsd」重放（刀2315）

病灶：`例 节点_成员` 的嵌套链分支（L41597）对 double 字段**同时**发 `movsd`（浮点消费者）
与 8 字节整数载（整型消费者）；IR 的 `态6` 只发后者 ⟹ matroskadec 首差 0x22e93。
修法：`浮死链[]` 快照（L41597 的 节点浮性 支内）+ 态6 的 `素六==8` 支补 `movsd`。

判据：
  1. `_t/t54.c` 双路 `.o` 整文件一致；
  2. `libavformat/matroskadec.c` 整文件一致（修前首差 0x22e93）；
  3. 既有守卫（前几刀的主锚，整文件一致）：af_aiir / af_afftdn / vf_normalize /
     vf_blend / demux / t49 / t51；
  4. 守卫：lua lapi / git diff / libpng pngread。
"""
from qcc_codegen import ENV_VAR as _QCGEN
import argparse
import hashlib
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
C = r'D:\qiyuan_home\corpus'
FFROOT = os.path.join(C, 'FFmpeg-n6.1.1')
FF = ['-I', os.path.join(C, 'ffmpeg_compat.h'), '-D', '_WIN32=1', '-D', 'HAVE_AV_CONFIG_H=1']
LUA = os.path.join(C, 'lua-5.4.7')
PNG = os.path.join(C, 'libpng-1.6.43')
PNGF = ['-I', os.path.join(C, 'png_compat.h'), '-I', PNG, '-I', os.path.join(C, 'zlib-1.3.1')]
GIT = r'C:\Users\Administrator\Desktop\git-2.45.2'
GITF = ['-I', os.path.join(ROOT, 'compat_prelude.h'), '-I', os.path.join(GIT, r'compat\regex'),
        '-I', GIT, '-D', '__STDC_VERSION__=199901L', '-D', '__GNUC__=5',
        '-D', '_WIN32=1', '-D', 'REG_STARTEND=1']

TARGETS = [
    ('t54.c', os.path.join(ROOT, '_t', 't54.c'), []),
    ('t49.c', os.path.join(ROOT, '_t', 't49.c'), []),
    ('t51.c', os.path.join(ROOT, '_t', 't51.c'), []),
    ('matroskadec.c', os.path.join(FFROOT, 'libavformat', 'matroskadec.c'), FF),
    ('af_aiir.c', os.path.join(FFROOT, 'libavfilter', 'af_aiir.c'), FF),
    ('af_afftdn.c', os.path.join(FFROOT, 'libavfilter', 'af_afftdn.c'), FF),
    ('vf_normalize.c', os.path.join(FFROOT, 'libavfilter', 'vf_normalize.c'), FF),
    ('vf_blend.c', os.path.join(FFROOT, 'libavfilter', 'vf_blend.c'), FF),
    ('demux.c', os.path.join(FFROOT, 'libavformat', 'demux.c'), FF),
    ('lapi.c', os.path.join(LUA, 'lapi.c'), ['-I', LUA]),
    ('diff.c', os.path.join(GIT, 'diff.c'), GITF),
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
    out = os.path.join(ROOT, '_t', '_crit_chain_double_deadload')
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
