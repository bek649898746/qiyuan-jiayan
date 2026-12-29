# -*- coding: utf-8 -*-
"""判据：`sizeof(*名->字段[...])` 的 postfix 链整条消费（刀2316）

病灶：`尺寸()` 的 `若 (词型表[词位] == 乘)` 分支（L18718）只消费 `*名->成员链`，
后面的 `[...]` 不消费 ⟹ 残余下标被外层 postfix 链挂到**外层表达式**：
`td->data[b][p] = av_calloc(..., sizeof(*td->data[b][p]))` 的 RHS 被解析成
`av_calloc(...)[b][p]`（QCC_DUMP=ast 直证）；局部声明形态直接 A1004。

判据：
  1. `_t/t55d.c` 双路 `.o` 整文件一致（修前首差 0x56b / 0x5d6a）；
  2. `_t/t56.c` / `_t/t56b.c`（修前 A1004 解析失败）能编译且双路一致；
  3. `_t/t55e.c`（同结构但无 sizeof）守卫仍一致；
  4. 真实语料用同一形态的站点整文件一致：vf_dctdnoiz（本刀增益，修前 DIFF）、
     af_adeclick / af_headphone / af_crossfeed / vf_cropdetect / vf_geq / vsrc_life；
  5. 既有守卫（前几刀主锚）：matroskadec / vf_blend / af_aiir / lua lapi / git diff / libpng pngread。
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
    ('t55d.c', os.path.join(ROOT, '_t', 't55d.c'), []),
    ('t55e.c', os.path.join(ROOT, '_t', 't55e.c'), []),
    ('t56.c', os.path.join(ROOT, '_t', 't56.c'), []),
    ('t56b.c', os.path.join(ROOT, '_t', 't56b.c'), []),
    ('vf_dctdnoiz.c', os.path.join(FFROOT, 'libavfilter', 'vf_dctdnoiz.c'), FF),
    ('af_adeclick.c', os.path.join(FFROOT, 'libavfilter', 'af_adeclick.c'), FF),
    ('af_headphone.c', os.path.join(FFROOT, 'libavfilter', 'af_headphone.c'), FF),
    ('af_crossfeed.c', os.path.join(FFROOT, 'libavfilter', 'af_crossfeed.c'), FF),
    ('vf_cropdetect.c', os.path.join(FFROOT, 'libavfilter', 'vf_cropdetect.c'), FF),
    ('vf_geq.c', os.path.join(FFROOT, 'libavfilter', 'vf_geq.c'), FF),
    ('af_vibrato.c', os.path.join(FFROOT, 'libavfilter', 'af_vibrato.c'), FF),
    ('matroskadec.c', os.path.join(FFROOT, 'libavformat', 'matroskadec.c'), FF),
    ('vf_blend.c', os.path.join(FFROOT, 'libavfilter', 'vf_blend.c'), FF),
    ('af_aiir.c', os.path.join(FFROOT, 'libavfilter', 'af_aiir.c'), FF),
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
    out = os.path.join(ROOT, '_t', '_crit_sizeof_postfix')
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
            print((r1.stderr or b'').decode('utf-8', 'replace')[-400:])
            print((r2.stderr or b'').decode('utf-8', 'replace')[-400:])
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
