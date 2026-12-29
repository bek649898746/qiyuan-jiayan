# -*- coding: utf-8 -*-
"""判据：双精度帧/静态目标 + 已是浮点的源 ⟹ IR 不得再补 32 位 `cvtsi2sd`（刀2293a）。

病灶（vf_blurdetect `calculate_blur` 0x63ff，同族 atempo/bm3d/deflicker 4 文件）：
  legacy：`movss xmm0,[rax] / cvtss2sd / cvtsd2ss / movss [rbp-X]`（值已在 xmm0）。
  IR（修前）：`... cvtss2sd / cvtsi2sd xmm0,eax / cvtsd2ss ...` —— 多一条 32 位整转浮，
  把已正确的 xmm0 覆盖成 eax 的转换值，随后 `cvtsd2ss` 存的是垃圾。
  探针（[OHT]/[OH2]）：站=14249（存帧1） 码位=25599 源=4246 源节点型=12 三浮=0 **节浮=1** 表达式浮=0
  ⟹ 回放期 `表达式是否浮(源)` 不可靠，而登记期 `节浮标[源]` 已正确记录「该节点按浮点发射过」。

修法（单行）：补转条件增加 `节浮标[源] == 0`（与既有 `三浮标[源] == 0` 同源）：
  `(源 >= 缓集 || (三浮标[源] == 0 && 节浮标[源] == 0))`

判据：下列真实语料双后端 `.o` 整文件一致（修前 DIFF，修后 SAME）：
  libavfilter/vf_blurdetect.c · af_atempo.c · vf_bm3d.c · vf_deflicker.c
备注：同族的 vf_deshake / vf_fftfilt / vf_geq 仍有后续首差，另挂台账。
"""
from qcc_codegen import ENV_VAR as _QCGEN
import argparse
import hashlib
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FF = ['-I', r'D:\qiyuan_home\corpus\ffmpeg_compat.h', '-D', '_WIN32=1',
      '-D', 'HAVE_AV_CONFIG_H=1']
FFROOT = r'D:\qiyuan_home\corpus\FFmpeg-n6.1.1'
FILES = [
    r'libavfilter\vf_blurdetect.c',
    r'libavfilter\af_atempo.c',
    r'libavfilter\vf_bm3d.c',
    r'libavfilter\vf_deflicker.c',
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(ROOT, 'qcc_zh_v2.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(ROOT, a.cc)
    if not os.path.exists(cc):
        print('[环境] 找不到编译器: %s' % cc)
        return 2
    out = os.path.join(ROOT, '_t', '_crit_float_reconv')
    os.makedirs(out, exist_ok=True)
    base = dict(os.environ)
    base[_QCGEN] = 'legacy'
    base['QCC_RT_PATH'] = os.path.join(ROOT, 'srclib', 'qcc_rt.c')
    for k in [k for k in base if k.startswith('QCC_DBG') or k == 'QCC_DUMP']:
        base.pop(k, None)
    ir = dict(base)
    ir[_QCGEN] = 'ir'
    bad = 0
    for rel in FILES:
        src = os.path.join(FFROOT, rel)
        if not os.path.exists(src):
            print('[环境] 找不到 %s' % src)
            return 2
        tag = os.path.splitext(os.path.basename(rel))[0]
        lo = os.path.join(out, tag + '.l.o')
        io_ = os.path.join(out, tag + '.i.o')
        r1 = subprocess.run([cc, src, '-c', '-o', lo] + FF, capture_output=True, env=base)
        r2 = subprocess.run([cc, src, '-c', '-o', io_] + FF, capture_output=True, env=ir)
        if r1.returncode or r2.returncode:
            print('[FAIL] %s 编译失败 rc=%d/%d' % (rel, r1.returncode, r2.returncode))
            print((r1.stderr + r2.stderr).decode('utf-8', 'replace')[-800:])
            bad = 1
            continue
        b1, b2 = open(lo, 'rb').read(), open(io_, 'rb').read()
        if b1 != b2:
            print('[FAIL] %s .o 不一致 legacy %d B (%s) / IR %d B (%s)' % (
                rel, len(b1), hashlib.sha256(b1).hexdigest()[:8],
                len(b2), hashlib.sha256(b2).hexdigest()[:8]))
            bad = 1
        else:
            print('[PASS] %s .o 整文件一致 (%d B, %s)' % (
                rel, len(b1), hashlib.sha256(b1).hexdigest()[:8]))
    return bad


if __name__ == '__main__':
    sys.exit(main())
