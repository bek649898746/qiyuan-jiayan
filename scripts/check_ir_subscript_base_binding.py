# -*- coding: utf-8 -*-
"""判据：下标基变量的名字解析走解析期绑定（刀2340）

病灶（legacy 真错码，_t/t104.c；ffmpeg libavfilter/vf_uspp.c filter_1phase 0x560b）：
- 函数体后部声明同名局部（`int offset;`）时，`例 节点_下标` 在码生成期用
  `查变量(变名)`（名字启发式）解析基变量；`覆盖序F` 被中间子表达式码生成清掉后
  命中后声明的局部标量，文件级静态数组分支/静态基址整段缺失（legacy 少
  `lea offset; shl row,1`，运行期读垃圾地址；gcc 金标准为静态数组元素）。
- `节绑[]` 由 `建节` 初始化为 -1，变量索引 0 是合法绑定；`绑到`/`节点绑定条`
  原判 `节绑[节] > 0` 把 0 号变量误当哨兵。

修法：
  1. `绑到` / `节点绑定条` 的哨兵判据改为 `节绑[节] >= 0`；
  2. `例 节点_下标` 入口/`变名`名字查询前/索引子式码生成后均重新 `绑到(子0[数])`，
     保证名字查询与后续 `变量是否静态(变名)` 等读解析期绑定。

判据：
  1. `_t/t104.c`（静态 2D/1D 数组 + 后声明同名局部）双路 `.o` 整文件一致；
  2. ffmpeg `libavfilter/vf_uspp.c`（filter_1phase）双路 `.o` 整文件一致。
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
    ('t104.c', os.path.join(ROOT, '_t', 't104.c'), []),
    ('vf_uspp.c', os.path.join(FFROOT, 'libavfilter', 'vf_uspp.c'), FFFLAGS),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(ROOT, 'qcc_zh_v2.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(ROOT, a.cc)
    if not os.path.exists(cc):
        print('[错误] 找不到编译器: %s' % cc)
        return 2
    out = os.path.join(ROOT, '_t', '_crit_subscript_base_binding')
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
