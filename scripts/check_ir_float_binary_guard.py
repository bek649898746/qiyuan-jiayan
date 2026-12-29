# -*- coding: utf-8 -*-
"""判据：浮点二元操作数转换判据与 legacy 同源 —— 浮比转回落补 `!表达式是否浮`（刀2334）

病灶（IR 侧错形，_t/t92b.c；libavfilter/vf_owdenoise.c filter 0x65d1）：
`compose2D2(s->plane[i+1], s->plane[i][0], s->plane[0] + 1, ...)`
- 左操作数 `s->plane[0]`（成员指针数组行）被 `表达式是否浮` 判真（表达式基浮 走成员数组/副优路径）
- legacy 浮点二元分支（L33425）：`若 (!节浮标[子] && !表达式是否浮(子)) 发整转浮(子)` ⟹ 不发转换
- IR 回放的 `浮比转(左)` 拿不到快照（转浮长=0）且 节浮标=0 ⟹ 回落 `旧挂()` 多发 `cvtsi2sd xmm0,eax`

根因：`浮比转` 的回落只查 `节浮标`，没有照 legacy 的 `!表达式是否浮` 守卫。
修法：回落条件补 `&& !(节 >= 0 && 节 < 槽上限 && 表达式是否浮(节))`。

判据：
  1. `_t/t92b.c`（成员指针数组行 `plane[0] + 1` 作实参）双路 `.o` 一致；
  2. 守卫 `_t/t92.c` / `_t/t92d.c`、ffmpeg `vf_owdenoise.c`（修前首差 0x65d1）、
     `vf_floodfill.c`、`vf_blend.c`。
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

TARGETS = [
    ('t92b.c', os.path.join(ROOT, '_t', 't92b.c'), []),
    ('t92.c', os.path.join(ROOT, '_t', 't92.c'), []),
    ('t92d.c', os.path.join(ROOT, '_t', 't92d.c'), []),
    ('vf_owdenoise.c', os.path.join(FFROOT, 'libavfilter', 'vf_owdenoise.c'), FF),
    ('vf_floodfill.c', os.path.join(FFROOT, 'libavfilter', 'vf_floodfill.c'), FF),
    ('vf_blend.c', os.path.join(FFROOT, 'libavfilter', 'vf_blend.c'), FF),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(ROOT, 'qcc_zh_v2.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(ROOT, a.cc)
    if not os.path.exists(cc):
        print('[错误] 找不到编译器: %s' % cc)
        return 2
    out = os.path.join(ROOT, '_t', '_crit_float_binary_guard')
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
