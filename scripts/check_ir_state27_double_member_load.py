# -*- coding: utf-8 -*-
"""判据：态27 双精度成员载去 `节浮标` 守卫（刀2331）

病灶（IR 侧错形，_t/t75.c）：
`(*queue)->time <= ts;`（double 成员，基是解引用）
- legacy：`movsd xmm0, [rax]`
- IR（修前）：`mov rax, [rax]` + `cvtsi2sd xmm0, eax`

根因：态27 的值载分支双精度门是 `下标属[].浮性 == 1 && 节浮标[节] != 0 && 节长标[节] == 0`；
`节浮标` 是 legacy 码生成期「值已在 xmm0」标记，静默首遍走登记支时不落 ⟹ 门恒假。
修法：判据改为 `浮性 == 1 && 节长标 == 0`（与 legacy `终捌` 同源）。

判据：
  1. `_t/t75.c` 双路 `.o` 一致；
  2. `_t/t82.c` / `_t/t83.c`（浮点算术链守卫）双路一致；
  3. 守卫：t73 / t77c / t79f7 / vf_floodfill / af_arnndn / avf_showvolume / vf_blend /
     vf_lut3d / lua lapi / git diff / libpng pngread。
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
    ('t75.c', os.path.join(ROOT, '_t', 't75.c'), []),
    ('t82.c', os.path.join(ROOT, '_t', 't82.c'), []),
    ('t83.c', os.path.join(ROOT, '_t', 't83.c'), []),
    ('t73.c', os.path.join(ROOT, '_t', 't73.c'), []),
    ('t77c.c', os.path.join(ROOT, '_t', 't77c.c'), []),
    ('t79f7.c', os.path.join(ROOT, '_t', 't79f7.c'), []),
    ('vf_floodfill.c', os.path.join(FFROOT, 'libavfilter', 'vf_floodfill.c'), FF),
    ('af_arnndn.c', os.path.join(FFROOT, 'libavfilter', 'af_arnndn.c'), FF),
    ('avf_showvolume.c', os.path.join(FFROOT, 'libavfilter', 'avf_showvolume.c'), FF),
    ('vf_blend.c', os.path.join(FFROOT, 'libavfilter', 'vf_blend.c'), FF),
    ('vf_lut3d.c', os.path.join(FFROOT, 'libavfilter', 'vf_lut3d.c'), FF),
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
    out = os.path.join(ROOT, '_t', '_crit_state27_double_member')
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
