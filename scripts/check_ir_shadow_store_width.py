# -*- coding: utf-8 -*-
"""判据：刀2245 —— 同名遮蔽下赋值存储宽度以「按偏移命中的条目」为准。

用法: python scripts/check_ir_shadow_store_width.py [--cc qcc_zh_v2.exe]

病灶（ffmpeg vf_convolution `param_init`，首差 #17430 off=0x11931）：
  块内 `char *p` 与外层 `int p` 同名；块退出后的 `p = 0`（外层 int）：
    · `查变量("p")` 返外层偏移（正确）；
    · `变量指元素("p")` 走名字链取到**块内** `char *p`（指元素=1）⟹ legacy 发 8 字节 `mov`，
      IR 的值槽按偏移绑定到外层条目（宽 4）⟹ `mov dword`。同一赋值里「偏移」与「是否指针」
      来自两个不同条目。
  实测最小复现 `_t/sh1.c`：legacy `mov qword [rbp-0x113c], rax` / IR `mov dword ..., eax`。

修法：赋值标量存储的「目标是否指针」用 `按偏移查条目(变名, 偏移)`（刀1309 同一唯一键）
  的 `指元素尺寸`；取不到才回落 `变量指元素(名)`。与 IR 的值槽绑定同源。

通过条件：最小复现 legacy / IR 的 .o **整文件字节相同**，且运行输出 `3 3`（gcc 一致）。
"""
from qcc_codegen import ENV_VAR as _QCGEN
import argparse
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

SRC = r'''
#include <stdio.h>

static int f(int c)
{
    int p;
    if (c) {
        char *p = 0;
        char *q = p;
        (void)q;
    }
    for (p = 0; p < 3; p++)
        ;
    return p;
}

int main(void)
{
    printf("%d %d\n", f(1), f(0));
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
    out = os.path.join(ROOT, '_t', '_crit2245')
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
    if got != '3 3':
        print('[FAIL] legacy 运行输出 %r (应 3 3)' % got)
        return 1
    print('[PASS] .o 整文件一致 (%d B) · 运行输出 %s' % (len(b1), got))
    return 0


if __name__ == '__main__':
    sys.exit(main())
