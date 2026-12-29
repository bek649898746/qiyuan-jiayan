# -*- coding: utf-8 -*-
"""判据：指针到数组变量的元素读（刀2318）

病灶（legacy 真错码）：`const double (*m)[3] = t[w]; return m[1][2] * x;`
- 上一条语句（多维数组初始化）把全局 `标拾` 留在 3；`m` 的链从不重设它 ⟹
  外层下标 `中系(1) >= 标拾(3)` 不成立 ⟹ **跳过最终元素载**，操作数压陈旧 xmm0。
  运行期实测 `_t/t66f.c`：legacy 0 / IR 12 / gcc 12。
- 同时，双精度数组的**行**（元素宽 > 8）在初始化器/值语境里被当标量做死浮点载（gcc/IR 不发）。

修法：
  1. 嵌套基链根是**指针变量**（数组==0 且 指元素/指深>0）时，`标拾` 归零；
  2. 变量基/静态基下标的浮点载分支加 `元素尺寸 <= 8` 门；新增「元素尺寸 > 8 ⟹ 行/结构体 =
     地址，不发载」分支。

判据：
  1. `_t/t66e.c` / `_t/t66f.c`（静态表 / 栈表 两种初始化）双路 `.o` 整文件一致；
  2. 守卫：t57 / t58 / t55d / t60b；
  3. 真实语料：vf_colorspace、vf_colormatrix（本刀增益）、avf_showspatial、af_mcompand、
     vf_colorconstancy、vf_fftdnoiz、vf_curves、vf_lut3d、af_adeclick；
  4. 跨套守卫：matroskadec / lua lapi / git diff / libpng pngread。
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
    ('t66e.c', os.path.join(ROOT, '_t', 't66e.c'), []),
    ('t66f.c', os.path.join(ROOT, '_t', 't66f.c'), []),
    ('t57.c', os.path.join(ROOT, '_t', 't57.c'), []),
    ('t58.c', os.path.join(ROOT, '_t', 't58.c'), []),
    ('t55d.c', os.path.join(ROOT, '_t', 't55d.c'), []),
    ('t60b.c', os.path.join(ROOT, '_t', 't60b.c'), []),
    ('vf_colorspace.c', os.path.join(FFROOT, 'libavfilter', 'vf_colorspace.c'), FF),
    ('vf_colormatrix.c', os.path.join(FFROOT, 'libavfilter', 'vf_colormatrix.c'), FF),
    ('avf_showspatial.c', os.path.join(FFROOT, 'libavfilter', 'avf_showspatial.c'), FF),
    ('af_mcompand.c', os.path.join(FFROOT, 'libavfilter', 'af_mcompand.c'), FF),
    ('vf_colorconstancy.c', os.path.join(FFROOT, 'libavfilter', 'vf_colorconstancy.c'), FF),
    ('vf_fftdnoiz.c', os.path.join(FFROOT, 'libavfilter', 'vf_fftdnoiz.c'), FF),
    ('vf_curves.c', os.path.join(FFROOT, 'libavfilter', 'vf_curves.c'), FF),
    ('vf_lut3d.c', os.path.join(FFROOT, 'libavfilter', 'vf_lut3d.c'), FF),
    ('af_adeclick.c', os.path.join(FFROOT, 'libavfilter', 'af_adeclick.c'), FF),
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
    out = os.path.join(ROOT, '_t', '_crit_ptr_to_array')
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
