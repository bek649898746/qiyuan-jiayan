# -*- coding: utf-8 -*-
"""判据：刀2215 —— `setpts eval_pts` 的两路指令序列（掩码地址后）一致。

用法: python scripts/check_ir_setpts_eval.py [--cc qcc_zh_v2.exe]

病灶：三元表达式的整型分支在浮点上下文少一条 `cvtsi2sd`（IR 用陈旧 xmm0）；
修法：`抽选择` 回放的分支补转只信 `转浮长` 快照（去掉 `节浮标` 守卫）。

判据只看 `eval_pts`：地址类操作数（call/jmp/rip 位移）掩码后逐条比较。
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
SRC = os.path.join(FF, r'libavfilter\setpts.c')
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
    tmp = os.path.join(os.environ.get('TEMP', r'C:\Windows\Temp'), 'qccsetpts')
    os.makedirs(tmp, exist_ok=True)
    lo = os.path.join(tmp, 'a.o')
    io_ = os.path.join(tmp, 'b.o')
    r1 = subprocess.run([cc, SRC, '-c', '-o', lo] + FLAGS, capture_output=True, env=base)
    env2 = dict(base)
    env2[_QCGEN] = 'ir'
    r2 = subprocess.run([cc, SRC, '-c', '-o', io_] + FLAGS, capture_output=True, env=env2)
    if r1.returncode or r2.returncode:
        print('[FAIL] compile rc=%d/%d' % (r1.returncode, r2.returncode))
        return 1
    A = fn_seq(lo, 'eval_pts')
    B = fn_seq(io_, 'eval_pts')
    if A is None or B is None:
        print('[FAIL] eval_pts not found (%s/%s)' % (A is not None, B is not None))
        return 1
    ok = A == B
    print('[%s] eval_pts: legacy=%d ins / ir=%d ins' % ('PASS' if ok else 'FAIL', len(A), len(B)))
    if not ok:
        for k, (x, y) in enumerate(zip(A, B)):
            if x != y:
                print('  first diff #%d: L=%s %s | I=%s %s' % (k, x[0], x[1], y[0], y[1]))
                break
    print('=== check_ir_setpts_eval: %s ===' % ('PASS' if ok else 'FAIL'))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
