#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""check_mid_o2_oracle —— G0-5 / G5：把 GCC 语义 oracle 纳入 IR 判据矩阵（蓝图 2026-12-29 · 虾米）。

背景：`check_gcc_oracle.py` 8 次全绿（parts=20 bad=0），但文件名不匹配 runner glob（check_ir_*/check_mid_*）
⟹ 不在矩阵内。本文件 = 合规入口（不改 oracle 本身口径）：
  * 默认调 `check_gcc_oracle.py --cc <cc> --n 100`；
  * 若经 runner 的 O2 包装器（QCC_REAL_CC 存在），使用真实编译器，避免包装标志与 oracle 内部分档比较互踩；
  * 透传 --n / --json；
  * 退出码 = oracle 退出码（0 PASS / 非0 RED）。
"""
import argparse
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
ORACLE = os.path.join(HERE, 'check_gcc_oracle.py')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(ROOT, 'qcc_zh_seed.exe'))
    ap.add_argument('--n', type=int, default=100)
    ap.add_argument('--json', default='no-write')
    a, _unk = ap.parse_known_args()
    cc = os.environ.get('QCC_REAL_CC') or a.cc
    if not os.path.isabs(cc):
        cc = os.path.join(ROOT, cc)
    cmd = [sys.executable, '-X', 'utf8', ORACLE, '--cc', cc, '--n', str(a.n), '--json', a.json]
    r = subprocess.run(cmd, cwd=ROOT)
    return r.returncode


if __name__ == '__main__':
    sys.exit(main())
