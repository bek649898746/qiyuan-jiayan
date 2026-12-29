# -*- coding: utf-8 -*-
"""判据：兜底重跑的块可见性（无主遍快照 ⟹ 放宽到函数级）（刀2323）

病灶：`avf_avectorscope.c` filter_frame 的 `x[0] > 0.f` 一类比较
- legacy：`mov r11d,eax; shl 2; lea rax,[rbp-0x1170]; add; movss; cvtss2sd`
- IR（修前）：只发索引 `mov eax,0`，基址/元素载整段缺失（压陈旧 xmm0）

根因：该比较的三元在 IR 两遍里都没有走 `码生成` 入口（父链全由 IR 回放）⟹
`值序快照/旁得快照/块深快照` 全 0；兜底「重跑 legacy 码生成」沿用回放态的外层块
上下文（值序=1075）⟹ 内层块局部 `src`（内薄=1076）`内薄 <= 值序` 恒假 ⟹
`变量码生成可见(src)=0` ⟹ 局部数组分支整段跳过。

修法：兜底在 `重跑入(节)` 之后，若 `块深快照[节]==0`，把重跑上下文放宽到函数级
（`值序=旁得=变量总数()`、`码块深=255`）；`查变量` 仍按最近声明取值，遮蔽语义
不依赖这处的收紧。

判据：
  1. avf_avectorscope（本刀增益，首差 0x7e44）与 vf_xfade（同族，首差 0x2a5be）双路 `.o` 一致；
  2. 守卫（浮点比较/局部数组/捕获族）：af_arnndn、avf_showspectrum、af_aiir、vf_curves、
     vf_lut3d、vf_blend、af_mcompand、vf_fftdnoiz、vf_colorconstancy；
  3. 跨套守卫：matroskadec / lua lapi / git diff / libpng pngread。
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
    ('avf_avectorscope.c', os.path.join(FFROOT, 'libavfilter', 'avf_avectorscope.c'), FF),
    ('vf_xfade.c', os.path.join(FFROOT, 'libavfilter', 'vf_xfade.c'), FF),
    ('af_arnndn.c', os.path.join(FFROOT, 'libavfilter', 'af_arnndn.c'), FF),
    ('avf_showspectrum.c', os.path.join(FFROOT, 'libavfilter', 'avf_showspectrum.c'), FF),
    ('af_aiir.c', os.path.join(FFROOT, 'libavfilter', 'af_aiir.c'), FF),
    ('vf_curves.c', os.path.join(FFROOT, 'libavfilter', 'vf_curves.c'), FF),
    ('vf_lut3d.c', os.path.join(FFROOT, 'libavfilter', 'vf_lut3d.c'), FF),
    ('vf_blend.c', os.path.join(FFROOT, 'libavfilter', 'vf_blend.c'), FF),
    ('af_mcompand.c', os.path.join(FFROOT, 'libavfilter', 'af_mcompand.c'), FF),
    ('vf_fftdnoiz.c', os.path.join(FFROOT, 'libavfilter', 'vf_fftdnoiz.c'), FF),
    ('vf_colorconstancy.c', os.path.join(FFROOT, 'libavfilter', 'vf_colorconstancy.c'), FF),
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
    out = os.path.join(ROOT, '_t', '_crit_rerun_block_context')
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
