# -*- coding: utf-8 -*-
"""判据：浮点上下文里的比较（bool → double，刀2313）

病灶（最小复现 `_t/t46.c`，ffmpeg `libavfilter/vf_blend.c` hardoverlay 同形）：
浮点父节点对比较操作数调用 `码生成浮(比较节点)`，而 `码生成浮` 的二元分支只处理四则
⟹ 比较指令**一条都不发**（xmm0 弹回左操作数）；且浮点入口从不 `装比较属性` ⟹ L1
位 10-12 为 0 ⟹ IR 用默认 `比等`（`>` 被编成 `sete`）；操作数转换次序也与 IR 相反。

修法：`码生成浮` 的比较分支按 `例 节点_二元`/`抽浮比` 同序发射（左 → 压浮0 → 右 →
总优一 → cvtsi2sd），并发 `抽浮比` + `装比较属性`；算术分支的操作数转换提前到
`压浮0`/`短弊` 之前。

判据：
  1. `_t/t44.c`（hardoverlay 原式）/ `t45.c` / `t46.c` / `t47.c` 双路 `.o` 整文件一致；
  2. `t46m` 运行：legacy 输出与 gcc 相同（三方一致）；
  3. `vf_blend.c` 整文件一致（修前首差 0x5ed85）；
  4. 守卫：vf_colorlevels / af_volume / af_aresample / lua lvm / git diff /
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
FFROOT = os.path.join(C, 'FFmpeg-n6.1.1')
FF = ['-I', os.path.join(C, 'ffmpeg_compat.h'), '-D', '_WIN32=1', '-D', 'HAVE_AV_CONFIG_H=1']
LUA = os.path.join(C, 'lua-5.4.7')
JPEG = os.path.join(C, 'libjpeg-turbo-3.0.3')
PNG = os.path.join(C, 'libpng-1.6.43')
PNGF = ['-I', os.path.join(C, 'png_compat.h'), '-I', PNG, '-I', os.path.join(C, 'zlib-1.3.1')]
GIT = r'C:\Users\Administrator\Desktop\git-2.45.2'
GITF = ['-I', os.path.join(ROOT, 'compat_prelude.h'), '-I', os.path.join(GIT, r'compat\regex'),
        '-I', GIT, '-D', '__STDC_VERSION__=199901L', '-D', '__GNUC__=5',
        '-D', '_WIN32=1', '-D', 'REG_STARTEND=1']

TARGETS = [
    ('t44.c', os.path.join(ROOT, '_t', 't44.c'), []),
    ('t45.c', os.path.join(ROOT, '_t', 't45.c'), []),
    ('t46.c', os.path.join(ROOT, '_t', 't46.c'), []),
    ('t47.c', os.path.join(ROOT, '_t', 't47.c'), []),
    ('vf_blend.c', os.path.join(FFROOT, 'libavfilter', 'vf_blend.c'), FF),
    ('vf_colorlevels.c', os.path.join(FFROOT, 'libavfilter', 'vf_colorlevels.c'), FF),
    ('af_volume.c', os.path.join(FFROOT, 'libavfilter', 'af_volume.c'), FF),
    ('af_aresample.c', os.path.join(FFROOT, 'libavfilter', 'af_aresample.c'), FF),
    ('lvm.c', os.path.join(LUA, 'lvm.c'), ['-I', LUA]),
    ('diff.c', os.path.join(GIT, 'diff.c'), GITF),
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
    out = os.path.join(ROOT, '_t', '_crit_float_cmp_value')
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
    # 运行检查：t46m 的 legacy 输出必须与 gcc 相同
    exe = os.path.join(out, 't46m.exe')
    r = subprocess.run([cc, os.path.join(ROOT, '_t', 't46m.c'), '-o', exe], capture_output=True, env=base)
    want = 'h(0.2)=0.0 h(0.7)=1.0 gm(3,1)=3.0 gm(3,0)=0.0 hf(2)=2.0 hf(0.1)=0.0'
    if r.returncode == 0 and os.path.exists(exe):
        rr = subprocess.run([exe], capture_output=True)
        txt = (rr.stdout or b'').decode('utf-8', 'replace').strip()
        if txt == want and rr.returncode == 0:
            print('[PASS] t46m 运行 legacy 与 gcc 一致: %s' % txt)
        else:
            print('[FAIL] t46m 运行 legacy: rc=%d %r (want %r)' % (rr.returncode, txt, want))
            bad = 1
    else:
        print('[FAIL] t46m 链接失败 rc=%d' % r.returncode)
        bad = 1
    return bad


if __name__ == '__main__':
    sys.exit(main())
