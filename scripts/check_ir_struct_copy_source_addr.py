# -*- coding: utf-8 -*-
"""判据：下标目标赋值的 >8B 构值变量 RHS 取地址口径（刀2341）

病灶（legacy 真错码，_t/t74j.c；ffmpeg libavfilter/avfiltergraph.c swap_channel_layouts_on_filter 0xcc64）：
- `例 节点_赋值` 下标目标公共 RHS 求值对 >8B 构值变量直接 `码生成(子1)`，`例 节点_变量`
  对 >8B 构值落标量兜底（`mov eax,[rbp+槽尾]`，把它当源地址）⟹ 整块拷贝从垃圾地址读；
  gcc 金标准拷贝整块构值，IR 态11/23/41 对值引用源已发 `取帧址`（地址）。
- 修法：legacy 在公共 RHS 处对 `节点_变量 && 构值尺寸>8 && !指元素 && !数组`（且目标基为
  成员/箭头/下标/解引用）改发 `缺捌`/`副失` 地址并落 `存源址[赋值节点]=1`；IR 各会直接
  `IR发节点(源)` 的存态（33/32/34/36）按 `存源址[]` 改发 `取帧址(值表偏-帧)`。

判据：
  1. `_t/t74j.c`（嵌套成员基下标结构体拷贝）双路 `.o` 整文件一致；
  2. `_t/t74d.c`（守卫：指针基数组结构体拷贝）双路 `.o` 整文件一致；
  3. ffmpeg `libavfilter/avfiltergraph.c` 双路 `.o` 整文件一致。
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
    ('t74j.c', os.path.join(ROOT, '_t', 't74j.c'), []),
    ('t74d.c', os.path.join(ROOT, '_t', 't74d.c'), []),
    ('avfiltergraph.c', os.path.join(FFROOT, 'libavfilter', 'avfiltergraph.c'), FFFLAGS),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(ROOT, 'qcc_zh_v2.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(ROOT, a.cc)
    if not os.path.exists(cc):
        print('[错误] 找不到编译器: %s' % cc)
        return 2
    out = os.path.join(ROOT, '_t', '_crit_struct_copy_source_addr')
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
