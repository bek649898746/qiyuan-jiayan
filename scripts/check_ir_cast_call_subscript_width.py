# -*- coding: utf-8 -*-
"""判据：显式指针转型的元素宽优先（调用基下标写）（刀2329）

病灶（legacy 真错码，_t/t79f7.c / _t/t79.c / sqlite3.c backupOnePage）：
`((u8 *)f(pg))[1] = 0;`（循环内；字段/元素宽 1）
- legacy（修前）：`shl r11d, 2` + `mov dword ptr [rax], ebx` —— 按 4 字节元素写
- IR：不缩放 + `mov byte ptr [rax], bl`（正确；gcc 金标准 1 字节）

根因：`例 节点_赋值` 的 `子0[数]==14` 通用支（基不是取址、`变节[0]==0`）把
`元素尺寸` 硬编码默认 4；`((T*)call())[i]` 的转型被解析期省略，标签落在基节点
`指元素[]` 上（与读路径 L42190 刀1498 同源）⟹ 未消费，写宽落 4。
修法：在取址基细化之后追加 `若 (指元素[子0[名一]] > 0) 元素尺寸 = 指元素[子0[名一]];`。

判据：
  1. `_t/t79f7.c`（循环内 `((u8*)call(pg))[1] = 0`）双路 `.o` 一致；
  2. `_t/t79.c`（backupOnePage 缩样）双路一致；
  3. `_t/t78.c`（同形非循环）双路一致（修前两侧同错 4 字节、修后同 1 字节）；
  4. `_t/t79e2.c` 双路一致；
  5. 守卫：t77c / t73 / t76 / vf_floodfill / af_arnndn / avf_showvolume / lapi / diff / pngread。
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
    ('t79f7.c', os.path.join(ROOT, '_t', 't79f7.c'), []),
    ('t79.c', os.path.join(ROOT, '_t', 't79.c'), []),
    ('t78.c', os.path.join(ROOT, '_t', 't78.c'), []),
    ('t79e2.c', os.path.join(ROOT, '_t', 't79e2.c'), []),
    ('t77c.c', os.path.join(ROOT, '_t', 't77c.c'), []),
    ('t73.c', os.path.join(ROOT, '_t', 't73.c'), []),
    ('t76.c', os.path.join(ROOT, '_t', 't76.c'), []),
    ('vf_floodfill.c', os.path.join(FFROOT, 'libavfilter', 'vf_floodfill.c'), FF),
    ('af_arnndn.c', os.path.join(FFROOT, 'libavfilter', 'af_arnndn.c'), FF),
    ('avf_showvolume.c', os.path.join(FFROOT, 'libavfilter', 'avf_showvolume.c'), FF),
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
    out = os.path.join(ROOT, '_t', '_crit_cast_call_sub_width')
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
