# -*- coding: utf-8 -*-
"""判据：刀2267 —— 赋值表达式作下标基时「基先于索引」（git submodule.c）。

用法: python scripts/check_ir_assign_base_order.py [--cc qcc_zh_v2.exe]

病灶（git submodule.c `validate_submodule_git_dir`，首差 0x2bb46）:
  `(p = git_dir + len - suffix_len)[-1] != '/'`
  —— 下标基是**赋值表达式**（节型表 10），legacy 的 `例 节点_下标` 走「泛型基」支：
  `码生成(基) → push → 索引 → pop`（基先于索引）。而 IR 登记只给「标量变量基」记 态14，
  赋值基仍落 态13（索引先）⟹ 字节序错（等长、语义等价，但不逐字节）。

修法：登记时把「基是赋值节点」也归入 态14（基先于索引），与 legacy 泛型基支同源。

通过条件：submodule.c 两模式整文件字节相同（旧 pin FAIL，首差 0x2bb46）。
"""
from qcc_codegen import ENV_VAR as _QCGEN
import argparse
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GIT = r'C:\Users\Administrator\Desktop\git-2.45.2'
SRC = os.path.join(GIT, 'submodule.c')
FLAGS = ['-I', os.path.join(ROOT, 'compat_prelude.h'),
         '-I', os.path.join(GIT, 'compat', 'regex'),
         '-I', GIT,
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
    if not os.path.exists(SRC):
        print('[环境] 找不到语料: %s' % SRC)
        return 2
    out = os.path.join(ROOT, '_t', '_crit2267')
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
        print('[FAIL] submodule.o 不一致: legacy %d B / IR %d B' % (len(b1), len(b2)))
        return 1
    print('[PASS] submodule.o 整文件一致 (%d B)' % len(b1))
    return 0


if __name__ == '__main__':
    sys.exit(main())
