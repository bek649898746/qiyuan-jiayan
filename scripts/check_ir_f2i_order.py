# -*- coding: utf-8 -*-
"""刀2146 「浮点源赋值的扩32 排在 cvttsd2si 之后」回归判据。

病灶（ffmpeg `libavformat/hlsproto.c` `parse_playlist`，
      `duration = atof(ptr) * AV_TIME_BASE;`，`duration` 为 `int64_t`）：
    LG: mulsd; cvttsd2si eax,xmm0; movsxd rax,eax; mov [rbp-X],rax
    IR: mulsd; movsxd rax,eax; cvttsd2si eax,xmm0; mov [rbp-X],rax
    IR 的 movsxd 扩展旧 eax（垃圾）⟹ 真错码。

根因：`抽存` 帧 8 字节分支 `扩32(子链[存子].首利一)` 在源重放后立即发，
      而浮点源（`存浮转[节]==2`）的 `cvttsd2si` 由 `现简()` 在其后才补发。
修法：`存浮转[节]==2` 时 `扩32` 延后到 `现简()` 之后（legacy 同序）。

判据：
  · `libavformat/hlsproto.c` 整 `.o` 相同（核心锚，修前必红）；
  · 守卫：af_astats.c / apetag.c / avio.c / vf_bilateral.c 保持 SAME。

用法：python scripts/check_ir_f2i_order.py [--cc qcc_zh_v2.exe]
"""
from qcc_codegen import ENV_VAR as _QCGEN
import argparse
import hashlib
import os
import subprocess
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FF = os.environ.get('FFMPEG_SRC') or r'D:\qiyuan_home\corpus\FFmpeg-n6.1.1'
FLAGS_FF = ['-I', r'D:\qiyuan_home\corpus\ffmpeg_compat.h',
            '-D', '_WIN32=1', '-D', 'HAVE_AV_CONFIG_H=1']

CASES = [
    ('libavformat/hlsproto.c', '核心锚 hlsproto.c'),
    ('libavfilter/af_astats.c', '守卫 af_astats.c'),
    ('libavformat/apetag.c', '守卫 apetag.c'),
    ('libavformat/avio.c', '守卫 avio.c'),
    ('libavfilter/vf_bilateral.c', '守卫 vf_bilateral.c'),
]


def h(p):
    return hashlib.sha256(open(p, 'rb').read()).hexdigest()


def run(cc, args, ir):
    e = dict(os.environ)
    if ir:
        e[_QCGEN] = 'ir'
    else:
        e[_QCGEN] = 'legacy'
    for k in [k for k in e if k.startswith('QCC_DBG') or k == 'QCC_DUMP']:
        e.pop(k, None)
    rt = os.path.join(REPO, 'srclib', 'qcc_rt.c')
    if os.path.exists(rt):
        e['QCC_RT_PATH'] = rt
    return subprocess.run([cc] + args, capture_output=True, env=e)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(REPO, 'qcc_zh_v2.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(REPO, a.cc)
    if not os.path.isfile(cc):
        print('SKIP（cc 缺失: %s）' % cc)
        return 0
    td = tempfile.mkdtemp(prefix='f2i_')
    bad = skip = 0

    for rel, label in CASES:
        src = os.path.join(FF, rel)
        if not os.path.isfile(src):
            print('SKIP %-28s（语料缺失）' % label)
            skip += 1
            continue
        lo = os.path.join(td, 'l.o')
        iob = os.path.join(td, 'i.o')
        r1 = run(cc, [src, '-c', '-o', lo] + FLAGS_FF, False)
        r2 = run(cc, [src, '-c', '-o', iob] + FLAGS_FF, True)
        if r1.returncode or r2.returncode:
            print('FAIL %-28s COMPILE lg=%d ir=%d' % (label, r1.returncode, r2.returncode))
            bad += 1
            continue
        ok = h(lo) == h(iob)
        if not ok:
            bad += 1
        print('%-4s %-28s 整 .o  %s/%s' % ('PASS' if ok else 'FAIL', label,
                                            h(lo)[:8], h(iob)[:8]))

    print('判据结果: %s（失败 %d，跳过 %d）' % ('PASS' if bad == 0 else 'FAIL', bad, skip))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
