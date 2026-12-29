# -*- coding: utf-8 -*-
"""判据：大/小构值三元分支的源是解引用（`m = cond ? *p : (S){0}`）地址口径（刀2339）

病灶（IR 侧错形，_t/t103.c / _t/t103b.c；ffmpeg libavformat/sbgdec.c generate_transition 0x1124d）：
- legacy `构值源址(解引用)` 走 `码生成免解引用=1; 码生成(计)`，`例 节点_解引用` 只重放基值
  （`mov rax,[rbp-槽]`）不发解引用载；
- IR `构值源址IR` 只置 `免解[计]=1`，未置 `IR源址口`（刀2255d 的构值源址口径计数），
  `抽载` 解引用回放在 `IR源址口 == 0` 时落入值读路径，多发一条 `mov eax,[rax]`
  （4 字节读，并破坏后续整块拷贝源地址）。

修法：`构值源址IR` 调用 `IR发节点(计)` 期间置 `IR源址口`（两支护 ++/--），
与态42/态11 整块拷贝源重放（刀2255d）同口径。

判据：
  1. `_t/t103.c`（24B 构造体三元，真分支 `*p`）；
  2. `_t/t103b.c`（8B 构造体三元，真分支 `*q`）；
  3. `_t/t99.c`（刀2337 守卫，大构值三元变量分支）；
  4. ffmpeg `libavformat/sbgdec.c` 双路 `.o` 整文件一致。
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
FFFLAGS = ['-I', os.path.join(C, 'ffmpeg_compat.h'), '-D', '_WIN32=1', '-D', 'HAVE_AV_CONFIG_H=1']

TARGETS = [
    ('t103.c', os.path.join(ROOT, '_t', 't103.c'), []),
    ('t103b.c', os.path.join(ROOT, '_t', 't103b.c'), []),
    ('t99.c', os.path.join(ROOT, '_t', 't99.c'), []),
    ('sbgdec.c', os.path.join(FFROOT, 'libavformat', 'sbgdec.c'), FFFLAGS),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(ROOT, 'qcc_zh_v2.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(ROOT, a.cc)
    if not os.path.exists(cc):
        print('[错误] 找不到编译器: %s' % cc)
        return 2
    out = os.path.join(ROOT, '_t', '_crit_ternary_struct_deref_src')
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
