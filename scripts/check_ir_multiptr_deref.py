# -*- coding: utf-8 -*-
"""判据：刀2246 —— 多级指针解引用（`*pp` / `(*pp)[i]`）的元素是**指针**，不按浮点读。

用法: python scripts/check_ir_multiptr_deref.py [--cc qcc_zh_v2.exe]

病灶（ffmpeg asrc_afirsrc `parse_string`，首差 #8512 off=0xa042）：
  `float **items` 的 `*items` 元素是 `float*`（8 字节整数），legacy 发 `mov rax,[rax]`；
  IR 的载型分类只看 `变量指浮`（float 基类型）⟹ 标成 f64 ⟹ `movsd xmm0,[rax]`。
  同一缺陷在 asrc_sinc `fir_to_phase` / vf_nnedi `allocate` 同形。

修法：载型判据加 `变量指深查(名) < 2` —— 指深 >= 2 时解出来的元素是「指针」，
  与 legacy 的 `指深>=2 && 元素宽==8 ⟹ 整数 8 字节` 同源。

通过条件：最小复现 legacy / IR 的 .o **整文件字节相同**，且运行输出 `12.5`（gcc 一致）。
"""
from qcc_codegen import ENV_VAR as _QCGEN
import argparse
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

SRC = r'''
#include <stdio.h>

static float sum(float **pp, int n)
{
    float *p = *pp;
    float s = 0;
    int i;
    for (i = 0; i < n; i++)
        s += p[i];
    return s;
}

static void set(float **pp, int i, float v)
{
    (*pp)[i] = v;
}

int main(void)
{
    float a[3] = {1.5f, 2.5f, 3.5f};
    float *pa = a;
    set(&pa, 1, 7.5f);
    printf("%.1f\n", sum(&pa, 3));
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
    out = os.path.join(ROOT, '_t', '_crit2246')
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
    if got != '12.5':
        print('[FAIL] legacy 运行输出 %r (应 12.5)' % got)
        return 1
    print('[PASS] .o 整文件一致 (%d B) · 运行输出 %s' % (len(b1), got))
    return 0


if __name__ == '__main__':
    sys.exit(main())
