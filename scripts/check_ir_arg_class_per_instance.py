# -*- coding: utf-8 -*-
"""判据：调用实参压栈类别按「执行实例」消费（刀2308）

病灶：同一 AST 调用节点在一遍里会被发射多次（switch case 体重复 / 赋值语句
的静默探测 + 真发射）。legacy 每次**重新**求值 `节长标`：
  第 1 份 冷 ⟹ 路0（`push rax`），
  第 2 份 已被实参代码生成烘热 ⟹ 路1（`sub rsp,8; mov [rsp],rax`）。
IR 重跑期原先读节点单槽快照 `调实路印[]`（first-write-wins）⟹ 第 2 份被压成
路0（实测 4xm.c fourxm_read_header 的 `av_int2float(AV_RL32(...))`，84d8）。

修法：`调决路[]` 本已按执行实例记链（L37229 每实例一条）；重跑期给一条独立
游标 `调决重游/调决重代`，逐实例读回第一遍记录的类别；实例链缺失时才回落
`调实路印` / 实时判据。

判据：
  1. `libavformat/4xm.c` 双路 `.o` 整文件一致（修前 DIFF @0x84d8）。
  2. 回归守卫：此前已 SAME 的同族文件保持整文件一致 ——
     af_crossfeed / vf_ssim360（刀2306）、vf_nnedi（刀2307）、
     vf_signature / vf_geq / f_drawgraph / setpts。
"""
from qcc_codegen import ENV_VAR as _QCGEN
import argparse
import hashlib
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
C = r'D:\qiyuan_home\corpus'
FF = ['-I', os.path.join(C, 'ffmpeg_compat.h'), '-D', '_WIN32=1', '-D', 'HAVE_AV_CONFIG_H=1']
FFROOT = os.path.join(C, 'FFmpeg-n6.1.1')

FILES = [
    ('libavformat', '4xm.c'),
    ('libavfilter', 'af_crossfeed.c'),
    ('libavfilter', 'vf_ssim360.c'),
    ('libavfilter', 'vf_nnedi.c'),
    ('libavfilter', 'vf_signature.c'),
    ('libavfilter', 'vf_geq.c'),
    ('libavfilter', 'f_drawgraph.c'),
    ('libavfilter', 'setpts.c'),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(ROOT, 'qcc_zh_v2.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(ROOT, a.cc)
    if not os.path.exists(cc):
        print('[错误] 找不到编译器: %s' % cc)
        return 2
    out = os.path.join(ROOT, '_t', '_crit_arg_class_per_instance')
    os.makedirs(out, exist_ok=True)
    base = dict(os.environ)
    base[_QCGEN] = 'legacy'
    base['QCC_RT_PATH'] = os.path.join(ROOT, 'srclib', 'qcc_rt.c')
    for k in [k for k in base if k.startswith('QCC_DBG') or k == 'QCC_DUMP']:
        base.pop(k, None)
    ir = dict(base)
    ir[_QCGEN] = 'ir'
    bad = 0
    for sub, fn in FILES:
        fsrc = os.path.join(FFROOT, sub, fn)
        if not os.path.exists(fsrc):
            print('[错误] 找不到 %s' % fsrc)
            bad = 1
            continue
        flo = os.path.join(out, fn + '.l.o')
        fio = os.path.join(out, fn + '.i.o')
        r1 = subprocess.run([cc, fsrc, '-c', '-o', flo] + FF, capture_output=True, env=base)
        r2 = subprocess.run([cc, fsrc, '-c', '-o', fio] + FF, capture_output=True, env=ir)
        if r1.returncode or r2.returncode:
            print('[FAIL] %s 编译失败 rc=%d/%d' % (fn, r1.returncode, r2.returncode))
            bad = 1
            continue
        b1, b2 = open(flo, 'rb').read(), open(fio, 'rb').read()
        if b1 != b2:
            print('[FAIL] %s .o 不一致 legacy %d B (%s) / IR %d B (%s)' % (
                fn, len(b1), hashlib.sha256(b1).hexdigest()[:8],
                len(b2), hashlib.sha256(b2).hexdigest()[:8]))
            bad = 1
        else:
            print('[PASS] %s .o 整文件一致 (%d B, %s)' % (
                fn, len(b1), hashlib.sha256(b1).hexdigest()[:8]))
    return bad


if __name__ == '__main__':
    sys.exit(main())
