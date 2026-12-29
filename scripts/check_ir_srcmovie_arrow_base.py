# -*- coding: utf-8 -*-
"""判据：刀2219 —— `src_movie movie_query_formats` 两路指令序列（掩码地址后）一致。

用法: python scripts/check_ir_srcmovie_arrow_base.py [--cc qcc_zh_v2.exe]

病灶：`取值形[]` 以基节点为键，同一基在两个使用点（lea 求址 / mov 值读）互相覆盖 ⟹
      IR 在值读处多发 `lea + 载`。修法：`取值形用[]` 按使用节点记录（1=mov / 2=lea），
      IR 优先读本表。
"""
from qcc_codegen import ENV_VAR as _QCGEN
import argparse
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'scripts'))
import check_ir_strict_parity as G

FF = r'D:\qiyuan_home\corpus\FFmpeg-n6.1.1'
SRC = os.path.join(FF, r'libavfilter\src_movie.c')
FLAGS = ['-I', r'D:\qiyuan_home\corpus\ffmpeg_compat.h',
         '-D', '_WIN32=1', '-D', 'HAVE_AV_CONFIG_H=1']


def fn_seq(path, name):
    spans, md = G.func_spans(path)
    for va, nm, code in spans:
        if nm == name:
            return [(i.mnemonic, re.sub(r'0x[0-9a-f]+', '0xX', i.op_str))
                    for i in md.disasm(code, va)]
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(ROOT, 'qcc_zh_v2.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(ROOT, a.cc)
    if not os.path.exists(cc):
        print('[环境] 找不到编译器: %s' % cc)
        return 2
    base = dict(os.environ)
    base[_QCGEN] = 'legacy'
    base['QCC_RT_PATH'] = os.path.join(ROOT, 'srclib', 'qcc_rt.c')
    for k in [k for k in base if k.startswith('QCC_DBG') or k == 'QCC_DUMP']:
        base.pop(k, None)
    out = os.path.join(ROOT, '_t', '_crit2219')
    os.makedirs(out, exist_ok=True)
    lo, io_ = os.path.join(out, 'a.o'), os.path.join(out, 'b.o')
    r1 = subprocess.run([cc, SRC, '-c', '-o', lo] + FLAGS, capture_output=True, env=base)
    env2 = dict(base)
    env2[_QCGEN] = 'ir'
    r2 = subprocess.run([cc, SRC, '-c', '-o', io_] + FLAGS, capture_output=True, env=env2)
    if r1.returncode or r2.returncode:
        print('[环境] 编译失败 rc=%d/%d' % (r1.returncode, r2.returncode))
        return 2
    L = fn_seq(lo, 'movie_query_formats')
    I = fn_seq(io_, 'movie_query_formats')
    if L is None or I is None:
        print('[环境] 找不到函数 movie_query_formats')
        return 2
    n = min(len(L), len(I))
    k = 0
    while k < n and L[k] == I[k]:
        k += 1
    if k != n or len(L) != len(I):
        print('[FAIL] 首差 #%d: L=%s %s | I=%s %s  (L=%d I=%d 条)'
              % (k, L[k][0] if k < len(L) else '-', L[k][1] if k < len(L) else '',
                 I[k][0] if k < len(I) else '-', I[k][1] if k < len(I) else '',
                 len(L), len(I)))
        return 1
    print('[PASS] movie_query_formats %d/%d 条掩码后逐条一致' % (len(L), len(I)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
