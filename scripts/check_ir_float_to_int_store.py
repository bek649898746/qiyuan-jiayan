# -*- coding: utf-8 -*-
"""判据：浮点值存入整型目标（float→int）按 C 截断并与 gcc 金标准一致。

用法: python scripts/check_ir_float_to_int_store.py [--cc qcc_zh_v1.exe]

通过条件（_t/t49m.c：嵌套链 double 成员 → uint16 lut 元素）：
  ① legacy / IR 两模式 .o 整文件字节相同；
  ② 运行输出为 `ret=1 2 300 sm=7 0` 与 `lut=2 0`（gcc 金标准）。
"""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main():
    cc = os.path.join(ROOT, 'qcc_zh_v2.exe')
    args = sys.argv[1:]
    if '--cc' in args:
        i = args.index('--cc')
        if i + 1 < len(args):
            cc = args[i + 1]
            if not os.path.isabs(cc):
                cc = os.path.join(ROOT, cc)
    cmd = [sys.executable, os.path.join(ROOT, 'scripts', 'check_local_probe.py'),
           '--cc', cc, '--src', os.path.join(ROOT, '_t', 't49m.c'),
           '--expect', 'ret=1 2 300 sm=7 0\\nlut=2 0',
           '--outdir', os.path.join(ROOT, '_t', '_crit_float_to_int_store')]
    return subprocess.run(cmd).returncode


if __name__ == '__main__':
    sys.exit(main())
