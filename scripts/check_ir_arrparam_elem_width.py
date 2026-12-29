# -*- coding: utf-8 -*-
"""判据：刀2243 —— 数组形参的元素宽以声明基类型为准（`double v[3]` 的元素宽 = 8）。

用法: python scripts/check_ir_arrparam_elem_width.py [--cc qcc_zh_v1.exe]

病灶（ffmpeg colorspace `ff_matrix_mul_3x3_vec` 首差 #4801）：
  形参解析的「数组参数」分支只置 `净环=1`，元素宽兜底恒 4（`若 元素尺寸 == 0 ⟹ 4`），
  与声明基类型无关 ⟹ `const double vec[3]` 的元素宽 = 4、`const double mat[3][3]` 的行宽 = 12。
  legacy 于是 `shl r11d,2`（应 3）+ `movsd [rax]`（地址按 4 缩放），IR 登记 素宽=4 ⟹ `mov eax,[rax]`。
  运行期两边都错：gcc `14 32 50` / legacy `0 5 0` / IR `2896479.4 inf 0.0`。

修法：数组形参的元素宽 = 声明基类型宽（char 1 / short 2 / float 4 / double 8 / long long 8 / 其余 4），
  与「指针到数组」形参的 `标量九` 同口径；不改任何发射逻辑 —— 两后端共用同一份变量表。

通过条件：
  1) 最小复现 `ff_matrix_mul_3x3_vec` 的 legacy / IR .o **整文件字节相同**；
  2) legacy 产物运行输出 = gcc 金标准 `14.0 32.0 50.0`（修前 `0.0 5.0 0.0`）。
"""
from qcc_codegen import ENV_VAR as _QCGEN
import argparse
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

SRC = r'''
#include <stdio.h>

void mul(double dst[3], const double vec[3], const double mat[3][3])
{
    int m;
    for (m = 0; m < 3; m++)
        dst[m] = vec[0] * mat[m][0] +
                 vec[1] * mat[m][1] +
                 vec[2] * mat[m][2];
}

int main(void)
{
    double d[3];
    double v[3] = {1, 2, 3};
    double m[3][3] = {{1, 2, 3}, {4, 5, 6}, {7, 8, 9}};
    mul(d, v, m);
    printf("%.1f %.1f %.1f\n", d[0], d[1], d[2]);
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
    out = os.path.join(ROOT, '_t', '_crit2243')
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
    if got != '14.0 32.0 50.0':
        print('[FAIL] legacy 运行输出 %r (应 gcc 金标准 14.0 32.0 50.0)' % got)
        return 1
    print('[PASS] .o 整文件一致 (%d B) · 运行输出 %s' % (len(b1), got))
    return 0


if __name__ == '__main__':
    sys.exit(main())
