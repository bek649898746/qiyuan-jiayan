# -*- coding: utf-8 -*-
"""判据（红）：多声明符聚合初始化 —— `B x = {{5}}, y = {{6}};` 丢第二个初始化式。

现状（open，order 528）：qcc 输出 `5 0`（y 未初始化），gcc `5 6`；两后端字节一致
（SAME-but-wrong）⟹ 属 legacy 初始化路径缺陷。`_t/t36.c`。
"""
from qcc_codegen import ENV_VAR as _QCGEN
import argparse
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def norm(b):
    return b.decode('utf-8', 'replace').replace('\r\n', '\n').replace('\r', '\n').strip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(ROOT, 'qcc_zh_v2.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(ROOT, a.cc)
    out = os.path.join(ROOT, '_t', '_crit_multi_decl')
    os.makedirs(out, exist_ok=True)
    base = dict(os.environ)
    base[_QCGEN] = 'legacy'
    base['QCC_RT_PATH'] = os.path.join(ROOT, 'srclib', 'qcc_rt.c')
    ir = dict(base)
    ir[_QCGEN] = 'ir'
    src = os.path.join(ROOT, '_t', 't36.c')
    el = os.path.join(out, 't36.l.exe')
    ei = os.path.join(out, 't36.i.exe')
    r1 = subprocess.run([cc, src, '-o', el], capture_output=True, env=base)
    r2 = subprocess.run([cc, src, '-o', ei], capture_output=True, env=ir)
    if r1.returncode or r2.returncode:
        print('[FAIL] t36 编译失败 rc=%d/%d' % (r1.returncode, r2.returncode))
        return 1
    o1 = norm(subprocess.run([el], capture_output=True).stdout)
    o2 = norm(subprocess.run([ei], capture_output=True).stdout)
    if o1 != '5 6' or o2 != '5 6':
        print('[FAIL] t36 运行 legacy=%r IR=%r（gcc 应为 %r）' % (o1, o2, '5 6'))
        return 1
    print('[PASS] t36 运行 legacy == IR == gcc（%r）' % o1)
    return 0


if __name__ == '__main__':
    sys.exit(main())
