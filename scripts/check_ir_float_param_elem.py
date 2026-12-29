# -*- coding: utf-8 -*-
"""判据：刀2244 —— float 形参（`float a[4]` / `float *p`）的元素宽与读宽。

用法: python scripts/check_ir_float_param_elem.py [--cc qcc_zh_v2.exe]

病灶（预存在）：
  形参解析对 `float` 只置 `存子=1, 单子=1`，`变参(..., 是否浮标 = 存子 && !净环, ...)`
  对指针/数组形参恒 0，且全解析器无 `指单/单标` 落表点 ⟹ `变量指单` 恒假；
  同时 `存子 && 指深一 > 0 ⟹ 元素尺寸 = 8` 把 `float *p` 的元素宽也当 8。
  ⟹ legacy `float a[4]` 的元素读发 `movsd`（8B，越界 4B），`float *p` 的 `p[i]` 步长 8。
  实测：`fsum` gcc 4321 / legacy 51522；`pf` gcc 321 / legacy 2。

修法（形参解析的单一事实源）：
  · `float *` 的元素宽 = 4（`float *a[4]` 的元素是指针，仍 8）；
  · 单精度 指针/数组 形参落 `指单=1`（`float *a[4]` 不落）⟹ legacy/IR 都走 movss+cvt。

通过条件（两项，缺一不可）：
  1) legacy / IR 的 .o **整文件字节相同**；
  2) legacy 运行输出 = gcc 金标准 `321.0 21.0` / `4321.0`。
"""
from qcc_codegen import ENV_VAR as _QCGEN
import argparse
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

SRC = r'''
#include <stdio.h>

static float pf(const float *p)
{
    return p[0] + 10 * p[1] + 100 * p[2];
}

static float fsum(const float a[4])
{
    return a[0] + 10 * a[1] + 100 * a[2] + 1000 * a[3];
}

int main(void)
{
    float a[4] = {1, 2, 3, 4};
    float d[3] = {1, 2, 3};
    printf("%.1f %.1f\n", pf(d), fsum(a));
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
    out = os.path.join(ROOT, '_t', '_crit2244')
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
    if got != '321.0 4321.0':
        print('[FAIL] legacy 运行输出 %r (应 gcc 金标准 321.0 4321.0)' % got)
        return 1
    print('[PASS] .o 整文件一致 (%d B) · 运行输出 %s' % (len(b1), got))
    return 0


if __name__ == '__main__':
    sys.exit(main())
