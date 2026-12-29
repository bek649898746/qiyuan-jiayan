# -*- coding: utf-8 -*-
"""判据：刀2270 —— `__func__` 在 IR 自引用护栏里按「当前函数名串」发射。

用法: python scripts/check_ir_func_ident.py [--cc qcc_zh_v2.exe]

病灶：
  ffmpeg libavformat/mux.c `write_packet_common` / libavfilter/graphparser.c
  `avfilter_graph_segment_apply_opts`（旧 pin 为 IR-UNIMPL）：
    `[ERR] IR-BACKEND-UNIMPL: 形态=载:自引用 节=N 名=__func__ …（值节点引用 失败回落成节点号）`
  —— `__func__` 不在变量表，`值节点引用` 必然失败回落成节点号 ⟹ 触发自引用护栏。

修法：
  `IR发节点体` 的自引用护栏（与 stderr/stdout/stdin、函数名 同一护栏、同一设计）补一支：
  名为 `__func__` 且 当前函数名 非空 ⟹ 在串表查当前函数名的槽（首遍由 legacy
  `例 节点_变量` 的 `__func__` 特判登记），发 `中串址`（发串词同源）。
  槽找不到仍 fail-closed。

通过条件：mux.o / graphparser.o 两模式整文件字节相同（旧 pin：IR 直接 UNIMPL 失败）。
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
    (r'libavformat\mux.c', 'mux.o'),
    (r'libavfilter\graphparser.c', 'graphparser.o'),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(ROOT, 'qcc_zh_v2.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(ROOT, a.cc)
    if not os.path.exists(cc):
        print('[环境] 找不到编译器: %s' % cc)
        return 2
    out = os.path.join(ROOT, '_t', '_crit2270')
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
