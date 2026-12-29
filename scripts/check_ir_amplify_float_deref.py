# -*- coding: utf-8 -*-
"""判据：刀2217 —— `vf_amplify amplify_frame` 两路指令序列（掩码地址后）一致。

用法: python scripts/check_ir_amplify_float_deref.py [--cc qcc_zh_v2.exe]

病灶：`码生成浮` 的「8 字节整数提升」判据 `表达式内重==8 && !表达式基浮` 对
      `*(float*)...` 误命中（内重取指针宽 8；基浮只认 double）⟹ `码生成` 已按 float
      载入 `movss+cvtss2sd`，随后又 `cvtsi2sd xmm0, rax` 用地址覆盖（真错码）。
修法：判据加 `&& !表达式是否浮(数)`，与下方 `节点浮性` 分支同源。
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
SRC = os.path.join(FF, r'libavfilter\vf_amplify.c')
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
    out = os.path.join(ROOT, '_t', '_crit2217')
    os.makedirs(out, exist_ok=True)
    lo, io_ = os.path.join(out, 'a.o'), os.path.join(out, 'b.o')
    r1 = subprocess.run([cc, SRC, '-c', '-o', lo] + FLAGS, capture_output=True, env=base)
    env2 = dict(base)
    env2[_QCGEN] = 'ir'
    r2 = subprocess.run([cc, SRC, '-c', '-o', io_] + FLAGS, capture_output=True, env=env2)
    if r1.returncode or r2.returncode:
        print('[环境] 编译失败 rc=%d/%d' % (r1.returncode, r2.returncode))
        return 2
    L = fn_seq(lo, 'amplify_frame')
    I = fn_seq(io_, 'amplify_frame')
    if L is None or I is None:
        print('[环境] 找不到函数 amplify_frame')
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
    print('[PASS] amplify_frame %d/%d 条掩码后逐条一致' % (len(L), len(I)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
