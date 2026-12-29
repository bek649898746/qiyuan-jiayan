# -*- coding: utf-8 -*-
"""判据：指针到指针成员字段的双下标浮点读宽（刀2320）

病灶：`s->combine_buffer[y] += s->color_buffer[x][y];`
（`float *combine_buffer; float **color_buffer;`）
- legacy：`movss xmm0,[rax]; cvtss2sd xmm0,xmm0`（4 字节单精度）
- IR（修前）：`mov eax,[rax]; movsxd rax,eax`（4 字节整数 + 符号扩展）

根因：通用「态13」登记用「指向元素的尺寸」给浮性定宽度，对 `float **` 字段取到
`字段指元素 = 8`（再解一级才是 float）⟹ 浮性=1（双精度）。但本装载点的 legacy
决策是 `元浮一 && 计进 == 4`（单精度）。修法：在该装载支把 `浮性` 直接登记为
legacy 就地发射的分支（`码生成内存浮→单/双`、`元浮一→计进 4 单 / 8 双`），
登记与发射同源。

判据：
  1. `_t/t69.c`（最小复现：结构体 `float *` + `float **` 双下标 `+=`）双路 `.o` 一致，
     且两路可执行文件运行返回 0（gcc 金标准 0）；
  2. 真实语料：avf_showspectrum（本刀增益，首差 0x1adca）；
  3. 守卫（嵌套基装载族）：vf_fftdnoiz、vf_colorconstancy、vf_curves、vf_lut3d、
     af_aiir、vf_blend、af_mcompand、vf_vif、vf_minterpolate；
  4. 跨套守卫：matroskadec / lua lapi / git diff / libpng pngread。
"""
from qcc_codegen import ENV_VAR as _QCGEN
import argparse
import hashlib
import os
import subprocess
import sys
import tempfile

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
    ('t69.c', os.path.join(ROOT, '_t', 't69.c'), []),
    ('avf_showspectrum.c', os.path.join(FFROOT, 'libavfilter', 'avf_showspectrum.c'), FF),
    ('vf_fftdnoiz.c', os.path.join(FFROOT, 'libavfilter', 'vf_fftdnoiz.c'), FF),
    ('vf_colorconstancy.c', os.path.join(FFROOT, 'libavfilter', 'vf_colorconstancy.c'), FF),
    ('vf_curves.c', os.path.join(FFROOT, 'libavfilter', 'vf_curves.c'), FF),
    ('vf_lut3d.c', os.path.join(FFROOT, 'libavfilter', 'vf_lut3d.c'), FF),
    ('af_aiir.c', os.path.join(FFROOT, 'libavfilter', 'af_aiir.c'), FF),
    ('vf_blend.c', os.path.join(FFROOT, 'libavfilter', 'vf_blend.c'), FF),
    ('af_mcompand.c', os.path.join(FFROOT, 'libavfilter', 'af_mcompand.c'), FF),
    ('vf_vif.c', os.path.join(FFROOT, 'libavfilter', 'vf_vif.c'), FF),
    ('vf_minterpolate.c', os.path.join(FFROOT, 'libavfilter', 'vf_minterpolate.c'), FF),
    ('matroskadec.c', os.path.join(FFROOT, 'libavformat', 'matroskadec.c'), FF),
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
    out = os.path.join(ROOT, '_t', '_crit_ptrarr_float_load')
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
    # 最小复现的运行闭环（两路各编可执行文件，运行须返回 0）
    src = os.path.join(ROOT, '_t', 't69.c')
    exes = []
    for tag, e in (('l', base), ('i', ir)):
        exe = os.path.join(out, 't69_%s.exe' % tag)
        r = subprocess.run([cc, src, '-o', exe], capture_output=True, env=e)
        if r.returncode:
            print('[FAIL] t69 可执行文件编译失败 (%s)' % tag)
            print((r.stderr or b'').decode('utf-8', 'replace')[-400:])
            bad = 1
            continue
        exes.append((tag, exe))
    for tag, exe in exes:
        q = subprocess.run([exe], capture_output=True)
        if q.returncode != 0:
            print('[FAIL] t69 运行返回 %d (%s)' % (q.returncode, tag))
            bad = 1
        else:
            print('[PASS] t69 运行返回 0 (%s)' % tag)
    return bad


if __name__ == '__main__':
    sys.exit(main())
