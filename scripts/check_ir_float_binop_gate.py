# -*- coding: utf-8 -*-
"""判据：刀2216 —— `vf_sab open_filter_param` 两路指令序列（掩码地址后）一致。

用法: python scripts/check_ir_float_binop_gate.py [--cc qcc_zh_v2.exe]

病灶：`码生成浮` 的二元入口判据用裸 `节浮标`（「已码生成」的时序标记），
      判父时子节点标记尚未落 ⟹ 浮点乘积落兜底 `码生成(数); 旧挂节(数)`，
      `码生成` 内部按 `表达式是否浮` 已发 movsd+mulsd，`旧挂节` 再补
      `cvtsi2sd xmm0, rax` 把乘积覆盖成地址值（真错码）。
修法：判据与 `例 节点_二元` 同源（`节浮标 || 表达式是否浮`）；分支内两处
      「整数操作数补转」守卫同步收窄。
判据只看 `open_filter_param`：地址类操作数（call/jmp/rip 位移）掩码后逐条比较。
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
SRC = os.path.join(FF, r'libavfilter\vf_sab.c')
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
    out = os.path.join(ROOT, '_t', '_crit2216')
    os.makedirs(out, exist_ok=True)
    lo, io_ = os.path.join(out, 'a.o'), os.path.join(out, 'b.o')
    r1 = subprocess.run([cc, SRC, '-c', '-o', lo] + FLAGS, capture_output=True, env=base)
    env2 = dict(base)
    env2[_QCGEN] = 'ir'
    r2 = subprocess.run([cc, SRC, '-c', '-o', io_] + FLAGS, capture_output=True, env=env2)
    if r1.returncode or r2.returncode:
        print('[环境] 编译失败 rc=%d/%d' % (r1.returncode, r2.returncode))
        return 2
    L = fn_seq(lo, 'open_filter_param')
    I = fn_seq(io_, 'open_filter_param')
    if L is None or I is None:
        print('[环境] 找不到函数 open_filter_param')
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
    print('[PASS] open_filter_param %d/%d 条掩码后逐条一致' % (len(L), len(I)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
