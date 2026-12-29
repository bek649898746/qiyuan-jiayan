# -*- coding: utf-8 -*-
"""判据：取址模式（码生成免解引用）在 `&数组[i]` 支原样交还调用者（刀2328）

病灶（legacy 真错码，_t/t77c.c g5）：
`&((u16 *)&p->aSegment[j])[i]`
- legacy（修前）：先算完整元素地址，再 `movzx eax, word [rax]` —— 返回**元素值**而不是地址
- IR：返回地址（正确）
- gcc 金标准：返回地址

根因：`例 节点_取址` 的 `素又一 == 12 || 14` 支把 `码生成免解引用` 置 1 后无条件清 0，
不恢复调用者原值；外层下标（取址基支）依赖该位跳过元素载入，基求值内部嵌套的 取址
一旦清零，外层就多发一条 `零扩展字 eax,[rax]`。

判据：
  1. `_t/t77c.c`（g5：成员下标 → 取址 → 转型 → 外层下标 → 取址）双路 `.o` 一致；
  2. `_t/t77.c`（结构体成员指针下标形态）双路一致；
  3. `_t/t77d.c` 运行（legacy）：取到的地址 == 期望地址（输出 1）；
  4. 守卫：t73.c（2325 转型标签）、t76.c（u16 元素读）、lua lapi、git diff、libpng pngread、
     ffmpeg vf_floodfill / af_arnndn / vf_showvolume。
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
    ('t77c.c', os.path.join(ROOT, '_t', 't77c.c'), []),
    ('t77.c', os.path.join(ROOT, '_t', 't77.c'), []),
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
    out = os.path.join(ROOT, '_t', '_crit_addr_mode_preserve')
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
    src = os.path.join(ROOT, '_t', 't77d.c')
    exe = os.path.join(out, 't77d_leg.exe')
    r = subprocess.run([cc, src, '-o', exe], capture_output=True, env=base)
    if r.returncode:
        print('[FAIL] t77d 运行判据 编译失败 rc=%d' % r.returncode)
        print((r.stderr or b'').decode('utf-8', 'replace')[-400:])
        bad = 1
    else:
        p = subprocess.run([exe], capture_output=True, env=base)
        got = p.stdout.decode('utf-8', 'replace').strip()
        ok = got == '1'
        print('%s t77d 运行 legacy=%r (期望 \'1\')' % ('[PASS]' if ok else '[FAIL]', got))
        if not ok:
            bad = 1
    return bad


if __name__ == '__main__':
    sys.exit(main())
