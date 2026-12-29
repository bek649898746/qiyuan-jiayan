# -*- coding: utf-8 -*-
"""判据：刀2262 —— 局部结构体值基成员的地址载体（rerere.c / pack-bitmap.c）。

用法: python scripts/check_ir_struct_member_addr_carrier.py [--cc qcc_zh_v2.exe]

病灶（git rerere.c `rerere_gc`，首差 0x2176e）：
  `id.collection->status_nr` 的内层成员 `id.collection` **只被 `内存地址` 遍历**、
  从不走 `例 节点_成员` ⟹ 原 态25 登记判据只收「指针/静态变量」⟹ 该节点 op=0；
  回放期 `内存地址` 在块作用域外解析失败、一个字节都不发 ⟹
  legacy `lea &id; mov collection; add 4` / IR `mov [rax]; add 4`（把残留 rax 当基）。

修法：态25 登记补收「构值局部变量基」（`指元素==0 && 指深==0 && 型序>=0 && !素系`），
基偏用 `变量基(名, 偏)`；回放 `取帧址 + [缓缩] + 尾浅`。

通过条件：`rerere.c` 的 legacy / IR .o **整文件字节相同**（旧 pin 为 DIFF，首差 0x2176e）。
"""
from qcc_codegen import ENV_VAR as _QCGEN
import argparse
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GIT = r'C:\Users\Administrator\Desktop\git-2.45.2'
SRC = os.path.join(GIT, 'rerere.c')
FLAGS = ['-I', r'C:\Users\Administrator\Desktop\qiyuan-jiayan\compat_prelude.h',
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
    out = os.path.join(ROOT, '_t', '_crit2262')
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
        print('[FAIL] .o 不一致: legacy %d B / IR %d B' % (len(b1), len(b2)))
        return 1
    print('[PASS] rerere.o 整文件一致 (%d B)' % len(b1))
    return 0


if __name__ == '__main__':
    sys.exit(main())
