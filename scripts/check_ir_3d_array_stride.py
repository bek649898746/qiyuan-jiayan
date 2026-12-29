# -*- coding: utf-8 -*-
"""判据：刀2249 —— 多级下标的步长以数组 域行数[层深] 为准（3D 数组中间层）。

用法: python scripts/check_ir_3d_array_stride.py [--cc qcc_zh_v2.exe]

病灶（ffmpeg vf_nnedi `filter_slice`，off=0xa95f）：
  `&s->coeffs[s->etype][s->nnsparam][s->nsize]`，`PredictorCoefficients coeffs[2][5][7]`（元素 88B）：
  第 1 层下标（n）的步长应为 域行数[1] = 7×88 = 616，旧 IR 落 `表达式内重` = 最内层 88；
  最外层 3080、最内层 88 两侧本就一致。
修法：`记下标(态13)` 的素宽 = 根数组 域行数[层深]（成员/箭头数组 + 真数组变量；
  指针-到-数组 的 域行数 是内层口径，不改）。

通过条件：`vf_nnedi.c` 的 legacy / IR .o **整文件字节相同**（旧 pin 为 DIFF）。
"""
from qcc_codegen import ENV_VAR as _QCGEN
import argparse
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FF = r'D:\qiyuan_home\corpus\FFmpeg-n6.1.1'
SRC = os.path.join(FF, r'libavfilter\vf_nnedi.c')
FLAGS = ['-I', r'D:\qiyuan_home\corpus\ffmpeg_compat.h',
         '-D', '_WIN32=1', '-D', 'HAVE_AV_CONFIG_H=1']


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(ROOT, 'qcc_zh_v2.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(ROOT, a.cc)
    if not os.path.exists(cc):
        print('[环境] 找不到编译器: %s' % cc)
        return 2
    if not os.path.exists(SRC):
        print('[环境] 找不到语料: %s' % SRC)
        return 2
    out = os.path.join(ROOT, '_t', '_crit2249')
    os.makedirs(out, exist_ok=True)
    base = dict(os.environ)
    base[_QCGEN] = 'legacy'
    base['QCC_RT_PATH'] = os.path.join(ROOT, 'srclib', 'qcc_rt.c')
    for k in [k for k in base if k.startswith('QCC_DBG') or k == 'QCC_DUMP']:
        base.pop(k, None)
    lo, io_ = os.path.join(out, 'a.o'), os.path.join(out, 'b.o')
    r1 = subprocess.run([cc, SRC, '-c', '-o', lo] + FLAGS, capture_output=True, env=base)
    env2 = dict(base)
    env2[_QCGEN] = 'ir'
    r2 = subprocess.run([cc, SRC, '-c', '-o', io_] + FLAGS, capture_output=True, env=env2)
    if r1.returncode or r2.returncode:
        print('[环境] 编译失败 rc=%d/%d' % (r1.returncode, r2.returncode))
        return 2
    b1, b2 = open(lo, 'rb').read(), open(io_, 'rb').read()
    if b1 != b2:
        print('[FAIL] .o 不一致: legacy %d B / IR %d B' % (len(b1), len(b2)))
        return 1
    print('[PASS] vf_nnedi.o 整文件一致 (%d B)' % len(b1))
    return 0


if __name__ == '__main__':
    sys.exit(main())
