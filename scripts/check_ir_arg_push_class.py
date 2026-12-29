# -*- coding: utf-8 -*-
"""判据：实参压栈类别在重跑遍必须沿用第一遍的快照（刀2306）。

病灶：legacy 调用实参的压栈类别分四路（0 短压 / 1 长压64 / 2 浮点栈置 / 3 浮点位模式），
`调实路印[]` 只记录 0/1；2/3 路在重跑遍（`重跑深 > 0`）重新求值条件
（`节浮标 / 节点浮性` 等缓存已被第一遍写热）⟹ 同一实参两遍类别不同：
  · `af_crossfeed.c filter_frame`：`reverse_samples(s->side[2], s->side[1], …)`
    （`double *side[3]` 元素是指针）L `movq+push` / I `栈置`；
  · `vf_ssim360.c` 同族。
修法：2/3 路也写 `调实路印 = 3/4`（类别+1）；重跑遍先读快照（`路记6`），
只有在无快照时才重新求值原条件。

判据：
  1. `libavfilter/af_crossfeed.c`、`libavfilter/vf_ssim360.c` 双后端 `.o` 整文件一致（修前均 DIFF）；
  2. 回归守门（此前 SAME 的敏感文件）：vf_geq / f_drawgraph / af_mcompand / vf_curves /
     vf_lut3d / vf_tmidequalizer / vf_amplify / setpts / vf_fftdnoiz / avf_showspatial / vf_signature。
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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(ROOT, 'qcc_zh_v2.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(ROOT, a.cc)
    if not os.path.exists(cc):
        print('[环境] 找不到编译器: %s' % cc)
        return 2
    out = os.path.join(ROOT, '_t', '_crit_arg_push_class')
    os.makedirs(out, exist_ok=True)
    base = dict(os.environ)
    base[_QCGEN] = 'legacy'
    base['QCC_RT_PATH'] = os.path.join(ROOT, 'srclib', 'qcc_rt.c')
    for k in [k for k in base if k.startswith('QCC_DBG') or k == 'QCC_DUMP']:
        base.pop(k, None)
    ir = dict(base)
    ir[_QCGEN] = 'ir'
    bad = 0
    files = ('af_crossfeed.c', 'vf_ssim360.c', 'vf_geq.c', 'f_drawgraph.c', 'af_mcompand.c',
             'vf_curves.c', 'vf_lut3d.c', 'vf_tmidequalizer.c', 'vf_amplify.c', 'setpts.c',
             'vf_fftdnoiz.c', 'avf_showspatial.c', 'vf_signature.c')
    for fn in files:
        fsrc = os.path.join(FFROOT, 'libavfilter', fn)
        if not os.path.exists(fsrc):
            print('[跳过] 找不到 %s' % fsrc)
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
