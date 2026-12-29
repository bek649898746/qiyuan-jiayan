# -*- coding: utf-8 -*-
"""判据：刀2254 —— 指针数组的「指向构序」落表（成员字段可解析，af_amerge）。

用法: python scripts/check_ir_ptrarr_pointee_struct.py [--cc qcc_zh_v2.exe]

病灶（ffmpeg af_amerge `try_push_frame`）：
  `AVFrame *inbuf[SWR_CH_MAX]` 的声明只把 `指内 = sizeof(AVFrame) = 480` 写进变量表，
  R801 又把 `型序标` 对指针置 -1 ⟹ `序七(inbuf[i])` 返 -1 ⟹ `inbuf[i]->data[0]`
  的字段解析失败 ⟹ `表达式内重` 穿透到 `变量指内(inbuf)` = 480，legacy 与 IR 各走一侧。

修法：
  · 新增 `变量指构序[65536]`；在 1D 指针 声明主支（`指内` 公式处）按 `整得/型定指构序` 落表；
  · 条目生命周期同步：`新条目名` 新建清 -1、`变偏指` 复用清 -1、`指针元补` 写入；
  · `序七` 的**下标**支在 `基序七 < 0` 且基为变量时回查该表（成员链由此解析到宿主结构体）。

通过条件：`af_amerge.c` 的 legacy / IR .o **整文件字节相同**（旧 pin 为 DIFF）。
"""
from qcc_codegen import ENV_VAR as _QCGEN
import argparse
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FF = r'D:\qiyuan_home\corpus\FFmpeg-n6.1.1'
SRC = os.path.join(FF, r'libavfilter\af_amerge.c')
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
    out = os.path.join(ROOT, '_t', '_crit2254')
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
    print('[PASS] af_amerge.o 整文件一致 (%d B)' % len(b1))
    return 0


if __name__ == '__main__':
    sys.exit(main())
