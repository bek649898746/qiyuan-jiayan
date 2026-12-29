# -*- coding: utf-8 -*-
"""判据（红转绿）：刀2270 待修 —— 重跑期调用实参压栈宽度（4xm 0x84d8）。

用法: python scripts/check_ir_rerun_arg_push.py [--cc qcc_zh_v2.exe]

病灶：ffmpeg libavformat/4xm.c `fourxm_read_header`，首差 0x84d8：
  legacy `sub rsp,8 ; mov qword [rsp],rax`（路1 = 64 位压栈）
  IR     `push rax`（路0 = 1 字节）
  该调用由 **重跑 legacy**（[RERUN] 节=4341）发射；legacy 路1 判据
  = `节长标[实参] || 查函数长(被调,槽)`，而快照只记前半。
  刀2269 试过「按 路k==1 发 64 位压栈」→ zlib/libpng/libjpeg/curl 四套倒退，已回滚（见
  `_evidence/20261213_knife2269/NEGATIVE_RESULT.md`）。

通过条件（红转绿）：4xm.o 两模式整文件字节相同。
"""
from qcc_codegen import ENV_VAR as _QCGEN
import argparse
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FF = r'D:\qiyuan_home\corpus\FFmpeg-n6.1.1'
SRC = os.path.join(FF, r'libavformat\4xm.c')
FLAGS = ['-I', r'D:\qiyuan_home\corpus\ffmpeg_compat.h',
         '-D', '_WIN32=1', '-D', 'HAVE_AV_CONFIG_H=1']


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
    out = os.path.join(ROOT, '_t', '_crit2270')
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
        print('[FAIL] 4xm.o 不一致: legacy %d B / IR %d B' % (len(b1), len(b2)))
        return 1
    print('[PASS] 4xm.o 整文件一致 (%d B)' % len(b1))
    return 0


if __name__ == '__main__':
    sys.exit(main())
