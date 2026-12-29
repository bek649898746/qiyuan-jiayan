# -*- coding: utf-8 -*-
"""判据：刀2194 的定向闭环（两路 -c，整 .o SHA256 相同）。

用法: python scripts/check_ir_corpus_fixes_2194.py [--cc qcc_zh_v2.exe]

病灶：态11「下标目标写」的浮点通道判据 `变基浮` 在回放期用 `查变量(名)+变量数组>0`
推导。赋值位于块内（`if (...) { double var_values[N]; … }`）时，重放期块作用域已退出、
名字解到外层/结构体同名字段 ⟹ `变量数组` 读 0 ⟹ 浮点目标走整数 push/存
（legacy 与 gcc 都是 `cvtsi2sd` + `movsd`）。
治本：`变基浮` 按登记期 `存基类[]`（1 局部 / 2 静态数组 / 3 静态指针）快照判定。

病例：
  · _t/p26.c —— 最小复现（嵌套块局部浮点数组 + 结构体同名字段 + int 源）
  · ffmpeg/libavfilter/af_dynaudnorm.c get_max_local_gain
  · ffmpeg/libavfilter/af_adynamicequalizer.c
  · ffmpeg/libavformat/mov.c
  · ffmpeg/libavfilter/f_sendcmd.c
  · ffmpeg/libavfilter/vf_qp.c
"""
from qcc_codegen import ENV_VAR as _QCGEN
import argparse
import hashlib
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FFROOT = r'D:\qiyuan_home\corpus\FFmpeg-n6.1.1'
FF_FLAGS = ['-I', r'D:\qiyuan_home\corpus\ffmpeg_compat.h', '-D', '_WIN32=1', '-D', 'HAVE_AV_CONFIG_H=1']

CASES = [
    (os.path.join(ROOT, '_t', 'p26.c'), [], 'knife2194 p26 (minimal)'),
    (os.path.join(FFROOT, 'libavfilter', 'af_dynaudnorm.c'), FF_FLAGS, 'knife2194 af_dynaudnorm'),
    (os.path.join(FFROOT, 'libavfilter', 'af_adynamicequalizer.c'), FF_FLAGS, 'knife2194 af_adynamicequalizer'),
    (os.path.join(FFROOT, 'libavformat', 'mov.c'), FF_FLAGS, 'knife2194 mov'),
    (os.path.join(FFROOT, 'libavfilter', 'f_sendcmd.c'), FF_FLAGS, 'knife2194 f_sendcmd'),
    (os.path.join(FFROOT, 'libavfilter', 'vf_qp.c'), FF_FLAGS, 'knife2194 vf_qp'),
]


def build(cc, src, out, env, flags):
    return subprocess.run([cc, src, '-c', '-o', out] + flags, capture_output=True, env=env)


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
    tmp = os.path.join(os.environ.get('TEMP', r'C:\Windows\Temp'), 'qccfix_2194')
    os.makedirs(tmp, exist_ok=True)
    bad = 0
    for src, flags, label in CASES:
        if not os.path.exists(src):
            print('[MISS] %s (源不存在: %s)' % (label, src))
            bad += 1
            continue
        lo = os.path.join(tmp, 'a.o')
        io_ = os.path.join(tmp, 'b.o')
        r1 = build(cc, src, lo, base, flags)
        env2 = dict(base)
        env2[_QCGEN] = 'ir'
        r2 = build(cc, src, io_, env2, flags)
        if r1.returncode or r2.returncode:
            print('[FAIL] %-32s rc=%d/%d' % (label, r1.returncode, r2.returncode))
            bad += 1
            continue
        h1 = hashlib.sha256(open(lo, 'rb').read()).hexdigest()
        h2 = hashlib.sha256(open(io_, 'rb').read()).hexdigest()
        ok = h1 == h2
        print('[%s] %-32s %s/%s' % ('PASS' if ok else 'FAIL', label, h1[:8], h2[:8]))
        if not ok:
            bad += 1
    print('=== check_ir_corpus_fixes_2194: %s (bad=%d) ===' % ('PASS' if bad == 0 else 'FAIL', bad))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
