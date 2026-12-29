# -*- coding: utf-8 -*-
"""判据：刀2247 —— 2D+ 数组作实参时，值引用基址与 `变量基` 同源（元素总数 × 最内层元素宽）。

用法: python scripts/check_ir_2d_array_arg_base.py [--cc qcc_zh_v2.exe]

病灶（ffmpeg avf_a3dscope `filter_frame`，首差 off=0x8f62）：
  `float matrix[4][4]` 作 `vmultiply(v, matrix, d)` 的实参时，legacy 用 `变量基` = 偏移 − 16×4（最内层宽），
  IR 的值引用 `值登变` 用 偏移 − 16×16（行宽）⟹ 基址低 192（`lea [rbp-0x1298]` vs `-0x1358`）。
  整文件 .text 等长、指令文本同形，仅该 lea 位移不同（逐字节比对可见）。

修法：`值登变` 的数组基址与 `变量基`（刀1183a）逐字同源：元素总数 × 指元素（回落 row/4）。

通过条件：最小复现（double[4][4] 作实参）legacy / IR 的 .o **整文件字节相同**，
且运行输出 `10.0 26.0 42.0 58.0`（gcc 一致）。
"""
from qcc_codegen import ENV_VAR as _QCGEN
import argparse
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

SRC = r'''
#include <stdio.h>

static void vmultiply(double v[4], double m[4][4], double d[4])
{
    int i, j;
    for (i = 0; i < 4; i++) {
        d[i] = 0;
        for (j = 0; j < 4; j++)
            d[i] += m[i][j] * v[j];
    }
}

int main(void)
{
    double matrix[4][4] = {{1, 2, 3, 4}, {5, 6, 7, 8}, {9, 10, 11, 12}, {13, 14, 15, 16}};
    double v[4] = {1, 1, 1, 1};
    double d[4];
    vmultiply(v, matrix, d);
    printf("%.1f %.1f %.1f %.1f\n", d[0], d[1], d[2], d[3]);
    return 0;
}
'''


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(ROOT, 'qcc_zh_v2.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(ROOT, a.cc)
    if not os.path.exists(cc):
        print('[环境] 找不到编译器: %s' % cc)
        return 2
    out = os.path.join(ROOT, '_t', '_crit2247')
    os.makedirs(out, exist_ok=True)
    src = os.path.join(out, 'repro.c')
    with open(src, 'w', encoding='utf-8', newline='\n') as f:
        f.write(SRC)
    base = dict(os.environ)
    base[_QCGEN] = 'legacy'
    base['QCC_RT_PATH'] = os.path.join(ROOT, 'srclib', 'qcc_rt.c')
    for k in [k for k in base if k.startswith('QCC_DBG') or k == 'QCC_DUMP']:
        base.pop(k, None)
    lo, io_, exe = (os.path.join(out, n) for n in ('a.o', 'b.o', 'a.exe'))
    r1 = subprocess.run([cc, src, '-c', '-o', lo], capture_output=True, env=base)
    env2 = dict(base)
    env2[_QCGEN] = 'ir'
    r2 = subprocess.run([cc, src, '-c', '-o', io_], capture_output=True, env=env2)
    if r1.returncode or r2.returncode:
        print('[环境] 编译失败 rc=%d/%d' % (r1.returncode, r2.returncode))
        return 2
    b1, b2 = open(lo, 'rb').read(), open(io_, 'rb').read()
    if b1 != b2:
        print('[FAIL] .o 不一致: legacy %d B / IR %d B' % (len(b1), len(b2)))
        return 1
    r3 = subprocess.run([cc, src, '-o', exe], capture_output=True, env=base)
    if r3.returncode:
        print('[环境] 链接失败 rc=%d' % r3.returncode)
        return 2
    got = subprocess.run([exe], capture_output=True).stdout.decode('utf-8', 'replace').strip()
    if got != '10.0 26.0 42.0 58.0':
        print('[FAIL] legacy 运行输出 %r (应 10.0 26.0 42.0 58.0)' % got)
        return 1
    print('[PASS] .o 整文件一致 (%d B) · 运行输出 %s' % (len(b1), got))
    return 0


if __name__ == '__main__':
    sys.exit(main())
