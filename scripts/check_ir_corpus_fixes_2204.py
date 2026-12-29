# -*- coding: utf-8 -*-
"""判据：刀2204 的定向闭环（两路 -c，整 .o SHA256 相同）。

用法: python scripts/check_ir_corpus_fixes_2204.py [--cc qcc_zh_v2.exe]

三处根因（同一族：浮点判据在「登记期/回放期」不同源）：
  ① `节点浮性` R461 只认 乘/除，漏 加/减 ⟹ legacy 对 `-alpha + i`（`0 - alpha` desugar）
     判非浮，发整数加（静默错值）。修：加/减 也递归看子节点。
  ② legacy 浮门在 `抽象二元码 == 抽指针加` 时仍开（`(double*)p + n` 被当浮点加）⟹
     指针算术既错值又让登记期不落 `指针素宽/指形`。修：指针加减不进浮点通道。
  ③ IR 态14 的双精度成员读恒发 8 字节整数载（`mov rax`），legacy 发 `movsd`。修：按
     `下标属[].浮性==1 && 节浮标 && !节长标` 发 `浮取 xmm0,[r0]`（与态13/25/26 同口径）。

病例：
  · _t/p30a.c    —— ① 最小复现（`-alpha + i`；修前 DIFF）
  · _t/p30b2.c   —— ② 最小复现（`((double*)s->d[ch]) + b*2`；修前 DIFF）
  · af_compand.c —— ③ 现场（`channels[i].attack`：修前 `movsd`/`mov rax` 1 字节差）
  · 其余 ffmpeg 音频/视频文件 —— 同族转绿与回归
"""
from qcc_codegen import ENV_VAR as _QCGEN
import argparse
import hashlib
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FF = r'D:\qiyuan_home\corpus\FFmpeg-n6.1.1'
FFLAGS = ['-I', r'D:\qiyuan_home\corpus\ffmpeg_compat.h',
          '-D', '_WIN32=1', '-D', 'HAVE_AV_CONFIG_H=1']


def ff(rel):
    return (os.path.join(FF, rel), FFLAGS)


CASES = [
    (os.path.join(ROOT, '_t', 'p30a.c'), [], 'knife2204 float +/- (minimal)'),
    (os.path.join(ROOT, '_t', 'p30b2.c'), [], 'knife2204 pointer add (minimal)'),
    (os.path.join(ROOT, '_t', 't1.c'), [], 'knife2204 int arith (regress)'),
    (os.path.join(ROOT, '_t', 'p33.c'), [], 'knife2207 int8_t condition (movsx)'),
    (os.path.join(ROOT, '_t', 'p31.c'), [], 'knife2208 pointer-to-array double elem'),
    (os.path.join(ROOT, '_t', 'p36.c'), [], 'knife2211 pointer-array single elem'),
    (os.path.join(ROOT, '_t', 'p39.c'), [], 'knife2213 float*[3] 2D single elem'),
    ff(r'libavfilter\af_compand.c') + ('knife2204 af_compand (state14 member)',),
    ff(r'libavfilter\af_atilt.c') + ('knife2204 af_atilt (float gate)',),
    ff(r'libavfilter\af_chorus.c') + ('knife2204 af_chorus (regress)',),
    ff(r'libavfilter\af_afir.c') + ('knife2204 af_afir (regress)',),
    ff(r'libavfilter\avf_aphasemeter.c') + ('knife2204 aphasemeter (regress)',),
    ff(r'libavfilter\vf_exposure.c') + ('knife2204 vf_exposure (regress)',),
    ff(r'libavfilter\vf_hue.c') + ('knife2204b vf_hue (state4 width guard)',),
    ff(r'libavfilter\af_hdcd.c') + ('knife2204b af_hdcd (regress)',),
]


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
    tmp = os.path.join(os.environ.get('TEMP', r'C:\Windows\Temp'), 'qccfix_2204')
    os.makedirs(tmp, exist_ok=True)
    bad = 0
    for src, flags, label in CASES:
        if not os.path.exists(src):
            print('[MISS] %-40s (源不存在: %s)' % (label, src))
            bad += 1
            continue
        lo = os.path.join(tmp, 'a.o')
        io_ = os.path.join(tmp, 'b.o')
        r1 = subprocess.run([cc, src, '-c', '-o', lo] + flags, capture_output=True, env=base)
        env2 = dict(base)
        env2[_QCGEN] = 'ir'
        r2 = subprocess.run([cc, src, '-c', '-o', io_] + flags, capture_output=True, env=env2)
        if r1.returncode or r2.returncode:
            print('[FAIL] %-40s rc=%d/%d' % (label, r1.returncode, r2.returncode))
            bad += 1
            continue
        h1 = hashlib.sha256(open(lo, 'rb').read()).hexdigest()
        h2 = hashlib.sha256(open(io_, 'rb').read()).hexdigest()
        ok = h1 == h2
        print('[%s] %-40s %s/%s' % ('PASS' if ok else 'FAIL', label, h1[:8], h2[:8]))
        if not ok:
            bad += 1
    print('=== check_ir_corpus_fixes_2204: %s (bad=%d) ===' % ('PASS' if bad == 0 else 'FAIL', bad))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
