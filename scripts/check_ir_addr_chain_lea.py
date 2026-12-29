# -*- coding: utf-8 -*-
"""判据：刀2255b —— 地址链的根变量读 = lea（(`*s)->f` 读/写两口径，aviobuf.c）。

用法: python scripts/check_ir_addr_chain_lea.py [--cc qcc_zh_v2.exe]

病灶（ffmpeg aviobuf.c `ffio_fdopen`，首差 0xdc91）：
  `(*s)->seekable |= …` 的读侧 legacy = `lea 槽; mov [rax]; mov [rax]; add 0x90; mov`
  （`内存地址(变量)` 发 lea，`内存地址(解引用)` 补一次载，箭头再补一次），
  IR 值引用分支只按宽度载 ⟹ 少 lea。写侧同一批节点 legacy 走 `码生成`（直接 mov）
  ⟹ 形状必须按**使用点**由消费者显式落 `免解[]`，不能只看登记期快照。

修法：
  · `抽载` 值引用分支：`免解[节]` 为真 ⟹ 局部变量发 `取帧址`、静态变量发 `缺捌`；
  · `抽载` 解引用分支：`免解[节]` 为真时复刻 `内存地址(解引用)` ——
    子节点按**地址**口径重放（显式置 `免解[子0] = 1`）再 `缓劣`；
    基是右值（取址/转型/指针算术）时只委托不载；值口径则显式清 `免解[子0]`。

通过条件：`aviobuf.c` 的 legacy / IR .o **整文件字节相同**（旧 pin 为 DIFF，首差 0xdc91）。
"""
from qcc_codegen import ENV_VAR as _QCGEN
import argparse
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FF = r'D:\qiyuan_home\corpus\FFmpeg-n6.1.1'
SRC = os.path.join(FF, r'libavformat\aviobuf.c')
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
    out = os.path.join(ROOT, '_t', '_crit2255b')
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
    print('[PASS] aviobuf.o 整文件一致 (%d B)' % len(b1))
    return 0


if __name__ == '__main__':
    sys.exit(main())
