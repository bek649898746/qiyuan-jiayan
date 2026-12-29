# -*- coding: utf-8 -*-
"""判据：二维指针数组 + 第三次下标（刀2317）

病灶：`T *f[N][M]` 的 `s->f[b][p][j]`。第 2 个下标（层数 == 场维）的元素是**指针槽**，
外层若还要索引（计双 > 0）必须先载指针值；第 3 个下标（层数 == 场维+1）的元素是
pointee 标量，浮点 pointee 必须走浮点读（movsd）。原判据只看 `表达式指深(子0)`，
它对成员数组行返回 0 ⟹ 中间层不载指针、末层按整数读（vf_colorconstancy
`td.data[..][..][job]`：legacy 用陈旧 xmm0 / IR cvtsi2sd；gcc 先载指针再 movsd）。

修法：在嵌套基分支按「成员字段自身的 域行数 维数」与「本节点到成员的下标层数」比较，
指针槽层补设 `码生成内存指`（legacy 在外层下标前载指针）+ `下标属[].值指位`（IR 同源），
pointee 层按 `终捌指/终捌单` 落 `元浮一` / `下标属[].浮性`。

判据：
  1. `_t/t57.c` 双路 `.o` 整文件一致（修前首差 0x7d / 0x8d）；
  2. 守卫：`_t/t57a.c`（二次下标 = 指针值）、`t57b.c`（一维指针数组 + 二次下标）、
     `t57c.c`（双指针变量）、`t57d.c` / `t57e.c` / `t57f.c`；
  3. 真实语料：vf_colorconstancy（本刀增益）、vf_fftdnoiz（二维 float 指针数组二次下标，
     不得误判为浮点元素）、vf_curves / vf_lut3d / af_adeclick / vf_geq；
  4. 既有守卫：af_aiir / matroskadec / vf_blend / lua lapi / git diff / libpng pngread。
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
    ('t57.c', os.path.join(ROOT, '_t', 't57.c'), []),
    ('t57a.c', os.path.join(ROOT, '_t', 't57a.c'), []),
    ('t57b.c', os.path.join(ROOT, '_t', 't57b.c'), []),
    ('t57c.c', os.path.join(ROOT, '_t', 't57c.c'), []),
    ('t57d.c', os.path.join(ROOT, '_t', 't57d.c'), []),
    ('t57e.c', os.path.join(ROOT, '_t', 't57e.c'), []),
    ('t57f.c', os.path.join(ROOT, '_t', 't57f.c'), []),
    ('t58.c', os.path.join(ROOT, '_t', 't58.c'), []),
    ('t59.c', os.path.join(ROOT, '_t', 't59.c'), []),
    ('vf_colorconstancy.c', os.path.join(FFROOT, 'libavfilter', 'vf_colorconstancy.c'), FF),
    ('vf_fftdnoiz.c', os.path.join(FFROOT, 'libavfilter', 'vf_fftdnoiz.c'), FF),
    ('vf_curves.c', os.path.join(FFROOT, 'libavfilter', 'vf_curves.c'), FF),
    ('vf_lut3d.c', os.path.join(FFROOT, 'libavfilter', 'vf_lut3d.c'), FF),
    ('af_adeclick.c', os.path.join(FFROOT, 'libavfilter', 'af_adeclick.c'), FF),
    ('vf_geq.c', os.path.join(FFROOT, 'libavfilter', 'vf_geq.c'), FF),
    ('af_aiir.c', os.path.join(FFROOT, 'libavfilter', 'af_aiir.c'), FF),
    ('avf_showspatial.c', os.path.join(FFROOT, 'libavfilter', 'avf_showspatial.c'), FF),
    ('af_mcompand.c', os.path.join(FFROOT, 'libavfilter', 'af_mcompand.c'), FF),
    ('matroskadec.c', os.path.join(FFROOT, 'libavformat', 'matroskadec.c'), FF),
    ('vf_blend.c', os.path.join(FFROOT, 'libavfilter', 'vf_blend.c'), FF),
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
    out = os.path.join(ROOT, '_t', '_crit_ptrarr_2d_third')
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
