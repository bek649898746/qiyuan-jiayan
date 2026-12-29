# -*- coding: utf-8 -*-
"""判据：刀2265 —— 成员/箭头基的二维行退化（数组元素作实参只给地址，asfdec_f）。

用法: python scripts/check_ir_member_row_decay.py [--cc qcc_zh_v2.exe]

病灶（ffmpeg libavformat/asfdec_f.c `asf_read_language_list`，首差 0x9089）：
  `av_strlcpy(asf->stream_languages[j], lang, sizeof(*asf->stream_languages));`
  —— `stream_languages` 是 `char [128][6]` 字段，`[j]` 的元素是 `char[6]`，
  C 6.3.2.1 数组退化 ⟹ 实参是**行地址**。legacy `push rax`（地址）；
  IR 态13 通用登记 `解引=1` ⟹ 多发 `mov eax,[rax]`（把行首 4 字节当指针）。

修法：`例 节点_下标` 的登记补一支（与刀1945 的变量基同源）——
  基是 成员/箭头、字段是数组（末凶一）、`域行数[0] > 表达式内重(基)`
  （行宽 > 最内层标量宽 ⟹ 元素是数组行）⟹ `下标属[].解引 = 0`（回放只给地址）。

通过条件：`asfdec_f.c` 的 legacy / IR .o **整文件字节相同**（旧 pin 为 DIFF，首差 0x9089）。
"""
from qcc_codegen import ENV_VAR as _QCGEN
import argparse
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FF = r'D:\qiyuan_home\corpus\FFmpeg-n6.1.1'
SRC = os.path.join(FF, r'libavformat\asfdec_f.c')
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
    out = os.path.join(ROOT, '_t', '_crit2265')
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
    print('[PASS] asfdec_f.o 整文件一致 (%d B)' % len(b1))
    return 0


if __name__ == '__main__':
    sys.exit(main())
