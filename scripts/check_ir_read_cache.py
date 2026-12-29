# -*- coding: utf-8 -*-
"""判据：git read-cache.c 两模式整 .o 一致（当前红）。

用法: python scripts/check_ir_read_cache.py [--cc qcc_zh_v2.exe]

病灶（2026-12-13 刀2274 侦察，pin 78C33CE7）：
  `load_cache_entries_threaded` 的内层循环 `nr += p->ieot->entries[j].nr;`
  （read-cache.c L2157；同类 L2173 `offset += ieot->entries[ieot_start + j].nr;`）
  首差 0x26137：legacy 直接 `pop rbx; add ebx,eax`（把 RHS 丢成了 LHS 自身，
  等于 `nr += nr`），IR 发完整的 `p->ieot->entries[j].nr` 地址链。
  ⟹ legacy 侧疑似真错码；最小复现 cmpsub/cmpsub2..6（同形、含真实结构布局）
  均两模式 SAME 且运行值正确 ⟹ 触发条件与上下文（大函数 / 前置调用）有关，待钉。
"""
from qcc_codegen import ENV_VAR as _QCGEN
import argparse
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GIT = r'C:\Users\Administrator\Desktop\git-2.45.2'
SRC = os.path.join(GIT, 'read-cache.c')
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
    out = os.path.join(ROOT, '_t', '_crit_readcache')
    os.makedirs(out, exist_ok=True)
    base = dict(os.environ)
    base[_QCGEN] = 'legacy'
    base['QCC_RT_PATH'] = os.path.join(ROOT, 'srclib', 'qcc_rt.c')
    for k in [k for k in base if k.startswith('QCC_DBG') or k == 'QCC_DUMP']:
        base.pop(k, None)
    ir = dict(base)
    ir[_QCGEN] = 'ir'
    lo, io_ = os.path.join(out, 'rc_l.o'), os.path.join(out, 'rc_i.o')
    r1 = subprocess.run([cc, SRC, '-c', '-o', lo] + GFLAGS, capture_output=True, env=base)
    r2 = subprocess.run([cc, SRC, '-c', '-o', io_] + GFLAGS, capture_output=True, env=ir)
    if r1.returncode or r2.returncode:
        print('[FAIL] read-cache.c 编译失败 rc=%d/%d' % (r1.returncode, r2.returncode))
        return 1
    b1, b2 = open(lo, 'rb').read(), open(io_, 'rb').read()
    if b1 != b2:
        print('[FAIL] read-cache.o 不一致: legacy %d B / IR %d B' % (len(b1), len(b2)))
        return 1
    print('[PASS] read-cache.o 整文件一致 (%d B)' % len(b1))
    return 0


if __name__ == '__main__':
    sys.exit(main())
