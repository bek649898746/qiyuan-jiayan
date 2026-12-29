# -*- coding: utf-8 -*-
"""判据：调用实参是「标量数组元素」时按值传递（当前红）。

用法: python scripts/check_ir_arg_subscript_value.py [--cc qcc_zh_v2.exe]

病灶（2026-12-13，pin FC932DBE）：git reftable/merged_test.c `merged_table_from_records`
  首差 0x10054：`write_test_table(&buf[i], refs[i], sizes[i]);` 的第三实参
  legacy `mov eax,[rax]`（载 4 字节值）→ push；IR 直接 `push rax`（推地址）。
  ⟹ 实参节点的 `免解`（地址口径）泄漏到值上下文；抽调 的清理只覆盖 `*p`（刀1941），
  未覆盖「标量数组元素」下标。
"""
from qcc_codegen import ENV_VAR as _QCGEN
import argparse
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GIT = r'C:\Users\Administrator\Desktop\git-2.45.2'
SRC = os.path.join(GIT, 'reftable', 'merged_test.c')
GFLAGS = ['-I', os.path.join(ROOT, 'compat_prelude.h'),
          '-I', os.path.join(GIT, 'compat', 'regex'), '-I', GIT,
          '-D', '__STDC_VERSION__=199901L', '-D', '__GNUC__=5',
          '-D', '_WIN32=1', '-D', 'REG_STARTEND=1']


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(ROOT, 'qcc_zh_v2.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(ROOT, a.cc)
    if not os.path.exists(cc):
        print('[环境] 找不到编译器: %s' % cc)
        return 2
    out = os.path.join(ROOT, '_t', '_crit_arg_sub')
    os.makedirs(out, exist_ok=True)
    base = dict(os.environ)
    base[_QCGEN] = 'legacy'
    base['QCC_RT_PATH'] = os.path.join(ROOT, 'srclib', 'qcc_rt.c')
    for k in [k for k in base if k.startswith('QCC_DBG') or k == 'QCC_DUMP']:
        base.pop(k, None)
    ir = dict(base)
    ir[_QCGEN] = 'ir'
    lo, io_ = os.path.join(out, 'mt_l.o'), os.path.join(out, 'mt_i.o')
    r1 = subprocess.run([cc, SRC, '-c', '-o', lo] + GFLAGS, capture_output=True, env=base)
    r2 = subprocess.run([cc, SRC, '-c', '-o', io_] + GFLAGS, capture_output=True, env=ir)
    if r1.returncode or r2.returncode:
        print('[FAIL] merged_test.c 编译失败 rc=%d/%d' % (r1.returncode, r2.returncode))
        return 1
    b1, b2 = open(lo, 'rb').read(), open(io_, 'rb').read()
    if b1 != b2:
        print('[FAIL] merged_test.o 不一致: legacy %d B / IR %d B' % (len(b1), len(b2)))
        return 1
    print('[PASS] merged_test.o 整文件一致 (%d B)' % len(b1))
    return 0


if __name__ == '__main__':
    sys.exit(main())
