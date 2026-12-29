# -*- coding: utf-8 -*-
"""判据：刀2266 —— 成员地址探测不得落字节（码生成浮 暂==15 分支 + 浮性捕获回放）。

用法: python scripts/check_ir_member_addr_probe.py [--cc qcc_zh_v2.exe]

病灶（ffmpeg libavformat/apngenc.c `apng_write_header`，首差 0x572f）:
  `(double)apng->last_delay.num / apng->last_delay.den`
  —— `码生成浮` 的成员分支先用 `内存地址()` 读出参（字段宽/构序），但该函数会把整条
  地址链直接发进代码流；字段非浮时地址被丢弃、随后 `码生成()` 又发一遍 ⟹ legacy 双发。
  IR 建链相本就静默 ⟹ 只一遍。同类：libavfilter/aeval.c 0x7553。

修法：
  ① `码生成浮` 成员分支：探测放进静默期（`静默发=1` 且 `内捕深=0`，既不落码也不进
     捕获缓冲）；非浮字段只发 `码生成` 一次，浮字段判明后真发一次地址。
  ② `浮捕==2` 捕获回放：删去原先为复现探测链而前置的基址链（捕获段本身已完整）。

通过条件：apngenc.o / aeval.o 两模式整文件字节相同；
回归守卫：avf_a3dscope.o（浮点变量写捕获跨度）、asrc_afirsrc.o（符号/重定位表）。
"""
from qcc_codegen import ENV_VAR as _QCGEN
import argparse
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FF = r'D:\qiyuan_home\corpus\FFmpeg-n6.1.1'
FLAGS = ['-I', r'D:\qiyuan_home\corpus\ffmpeg_compat.h',
         '-D', '_WIN32=1', '-D', 'HAVE_AV_CONFIG_H=1']
FILES = [
    (r'libavformat\apngenc.c', 'apngenc.o'),
    (r'libavfilter\aeval.c', 'aeval.o'),
    (r'libavfilter\avf_a3dscope.c', 'avf_a3dscope.o'),
    (r'libavfilter\asrc_afirsrc.c', 'asrc_afirsrc.o'),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(ROOT, 'qcc_zh_v2.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(ROOT, a.cc)
    if not os.path.exists(cc):
        print('[环境] 找不到编译器: %s' % cc)
        return 2
    out = os.path.join(ROOT, '_t', '_crit2266')
    os.makedirs(out, exist_ok=True)
    base = dict(os.environ)
    base[_QCGEN] = 'legacy'
    base['QCC_RT_PATH'] = os.path.join(ROOT, 'srclib', 'qcc_rt.c')
    for k in [k for k in base if k.startswith('QCC_DBG') or k == 'QCC_DUMP']:
        base.pop(k, None)
    rc = 0
    for rel, name in FILES:
        src = os.path.join(FF, rel)
        if not os.path.exists(src):
            print('[环境] 找不到语料: %s' % src)
            return 2
        lo, io_ = os.path.join(out, 'a_' + name), os.path.join(out, 'b_' + name)
        r1 = subprocess.run([cc, src, '-c', '-o', lo] + FLAGS, capture_output=True, env=base)
        env2 = dict(base)
        env2[_QCGEN] = 'ir'
        r2 = subprocess.run([cc, src, '-c', '-o', io_] + FLAGS, capture_output=True, env=env2)
        if r1.returncode or r2.returncode:
            print('[FAIL] %s 编译失败 rc=%d/%d' % (rel, r1.returncode, r2.returncode))
            rc = 1
            continue
        b1, b2 = open(lo, 'rb').read(), open(io_, 'rb').read()
        if b1 != b2:
            print('[FAIL] %s .o 不一致: legacy %d B / IR %d B' % (rel, len(b1), len(b2)))
            rc = 1
        else:
            print('[PASS] %s 整文件一致 (%d B)' % (rel, len(b1)))
    return rc


if __name__ == '__main__':
    sys.exit(main())
