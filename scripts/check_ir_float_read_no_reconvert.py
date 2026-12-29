# -*- coding: utf-8 -*-
"""判据：浮点读已完成，回退路径不得再补 int→double 转换（刀2301）。

病灶：`码生成浮` 的回退支 `码生成(数); 发整转浮(数); 旧挂节(数);` 对**已经由读路径
把值放进 xmm0** 的节点再补一条 `cvtsi2sd`：
  · ffmpeg `libavfilter/af_mcompand.c` crossover 0xc615：legacy
    `movsd xmm0,[rax]` 后紧跟 `cvtsi2sd xmm0,eax`（用 eax 覆盖刚加载的 double），
    IR 没有这条（值正确）⟹ 逐字节 DIFF，且 legacy 是**真错值**。
修法（结构性 · 一次判据）：回退支先记 `节浮标[数]`，`码生成(数)` 返回后若该标志
**本次由浮点读路径新置**（之前为 0），说明值已在 xmm0 ⟹ 跳过 `发整转浮 + 旧挂节`。

判据：
  1. `libavfilter/af_mcompand.c` 双后端 `.o` 整文件一致（修前 DIFF）；
  2. 回归守门（浮点读/转换密集且此前 SAME）：f_drawgraph / vf_signature /
     vf_geq / vf_fftdnoiz / avf_showspatial / vf_curves / vf_lut3d /
     vf_tmidequalizer / vf_amplify / af_asetrate / vf_setpts。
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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(ROOT, 'qcc_zh_v2.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(ROOT, a.cc)
    if not os.path.exists(cc):
        print('[环境] 找不到编译器: %s' % cc)
        return 2
    out = os.path.join(ROOT, '_t', '_crit_floatread')
    os.makedirs(out, exist_ok=True)
    base = dict(os.environ)
    base[_QCGEN] = 'legacy'
    base['QCC_RT_PATH'] = os.path.join(ROOT, 'srclib', 'qcc_rt.c')
    for k in [k for k in base if k.startswith('QCC_DBG') or k == 'QCC_DUMP']:
        base.pop(k, None)
    ir = dict(base)
    ir[_QCGEN] = 'ir'
    bad = 0

    files = ('af_mcompand.c', 'f_drawgraph.c', 'vf_signature.c', 'vf_geq.c',
             'vf_fftdnoiz.c', 'avf_showspatial.c', 'vf_curves.c', 'vf_lut3d.c',
             'vf_tmidequalizer.c', 'vf_amplify.c', 'af_asetrate.c', 'setpts.c')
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
