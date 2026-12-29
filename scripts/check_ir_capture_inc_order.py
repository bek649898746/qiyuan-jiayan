# -*- coding: utf-8 -*-
"""判据：赋值跨度内的自增双写（捕22 漏置 捕赋值活）（刀2324）

病灶：`s->points[s->front++].y = y;`（字段宽 1/2 字节的成员写）
- legacy：先取 RHS 并压栈 → 再算 LHS（含 `front++`）→ 基址 → 存
- IR（修前）：先算 LHS（`front++`）→ 再取 RHS → 基址 → 存（字节等长、次序相反）

根因：`捕22` 开跨度时漏置 `捕赋值活`；`-c` 下 `(!链接模式 || 捕赋值活)` 为假 ⟹ 自增字节
只进 `增减缓` 不入跨度，缺口登记又因 `调用属 != 内捕节[0]` 不命中 ⟹ 回放时
`回放子树增减` 把 `++` 提前补发。修法：`捕22` 打开时 `捕赋值活=1`、关闭时清 0
（与 捕V8/捕S8 同口径）。

判据：
  1. `_t/t72d.c`（两连续成员写，第二条带 `front++`）双路 `.o` 一致；
  2. 真实语料：vf_floodfill（本刀增益，首差 0xa1b2）；
  3. 守卫（赋值跨度/浮点存/成员写族）：af_arnndn、avf_showspectrum、avf_avectorscope、
     vf_xfade、vf_fftdnoiz、af_aiir、vf_curves、vf_lut3d、vf_blend、af_mcompand；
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
    ('t72d.c', os.path.join(ROOT, '_t', 't72d.c'), []),
    ('vf_floodfill.c', os.path.join(FFROOT, 'libavfilter', 'vf_floodfill.c'), FF),
    ('af_arnndn.c', os.path.join(FFROOT, 'libavfilter', 'af_arnndn.c'), FF),
    ('avf_showspectrum.c', os.path.join(FFROOT, 'libavfilter', 'avf_showspectrum.c'), FF),
    ('avf_avectorscope.c', os.path.join(FFROOT, 'libavfilter', 'avf_avectorscope.c'), FF),
    ('vf_xfade.c', os.path.join(FFROOT, 'libavfilter', 'vf_xfade.c'), FF),
    ('vf_fftdnoiz.c', os.path.join(FFROOT, 'libavfilter', 'vf_fftdnoiz.c'), FF),
    ('af_aiir.c', os.path.join(FFROOT, 'libavfilter', 'af_aiir.c'), FF),
    ('vf_curves.c', os.path.join(FFROOT, 'libavfilter', 'vf_curves.c'), FF),
    ('vf_lut3d.c', os.path.join(FFROOT, 'libavfilter', 'vf_lut3d.c'), FF),
    ('vf_blend.c', os.path.join(FFROOT, 'libavfilter', 'vf_blend.c'), FF),
    ('af_mcompand.c', os.path.join(FFROOT, 'libavfilter', 'af_mcompand.c'), FF),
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
    out = os.path.join(ROOT, '_t', '_crit_capture_inc_order')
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
