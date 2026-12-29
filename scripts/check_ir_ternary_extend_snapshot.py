# -*- coding: utf-8 -*-
"""判据：三元分支的 `扩32` 决策快照（刀2322）

病灶：`cond ? a : b` 的某个 32 位整数分支
- legacy：`mov eax,[rax]; jmp`（整数支当时 `节点长性` 为假 ⟹ 不扩；浮点支从不扩）
- IR（修前）：`mov eax,[rax]; movsxd rax,eax; jmp`（回放期重算 `节点长性` 为真 ⟹ 多一条扩展）

根因：`抽选择` 回放对两分支都按重算的 `节点长性(节,-1)` 补 `扩32`；legacy 的决策依赖
当时的 `节长标` 状态（两遍分叉）。修法：legacy 在三元两分支把「本次是否真发 `扩32`」
记进 `存扩[]` 的 bit0/bit1，回放只读快照。

判据：
  1. `_t/t71.c`（三元真/假分支、long 目标）双路 `.o` 一致；
  2. 真实语料：avf_showfreqs（本刀增益，首差 0xd6ee）；
  3. 守卫（三元/浮点上下文族）：setpts、af_asetrate、af_amix、vf_lut3d、af_arnndn、
     avf_showspectrum、vf_curves、af_aiir、vf_blend、vf_fftdnoiz；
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
    ('t71.c', os.path.join(ROOT, '_t', 't71.c'), []),
    ('avf_showfreqs.c', os.path.join(FFROOT, 'libavfilter', 'avf_showfreqs.c'), FF),
    ('setpts.c', os.path.join(FFROOT, 'libavfilter', 'setpts.c'), FF),
    ('af_asetrate.c', os.path.join(FFROOT, 'libavfilter', 'af_asetrate.c'), FF),
    ('af_amix.c', os.path.join(FFROOT, 'libavfilter', 'af_amix.c'), FF),
    ('vf_lut3d.c', os.path.join(FFROOT, 'libavfilter', 'vf_lut3d.c'), FF),
    ('af_arnndn.c', os.path.join(FFROOT, 'libavfilter', 'af_arnndn.c'), FF),
    ('avf_showspectrum.c', os.path.join(FFROOT, 'libavfilter', 'avf_showspectrum.c'), FF),
    ('vf_curves.c', os.path.join(FFROOT, 'libavfilter', 'vf_curves.c'), FF),
    ('af_aiir.c', os.path.join(FFROOT, 'libavfilter', 'af_aiir.c'), FF),
    ('vf_blend.c', os.path.join(FFROOT, 'libavfilter', 'vf_blend.c'), FF),
    ('vf_fftdnoiz.c', os.path.join(FFROOT, 'libavfilter', 'vf_fftdnoiz.c'), FF),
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
    out = os.path.join(ROOT, '_t', '_crit_ternary_extend_snapshot')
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
