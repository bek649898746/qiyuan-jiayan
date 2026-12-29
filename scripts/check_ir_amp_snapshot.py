# -*- coding: utf-8 -*-
"""刀2151 「&局部变量 发射时刻帧大小快照」回归判据。

病灶（ffmpeg tee.c `&options`）：
    LG: lea rax,[rbp-0x1820]   （legacy 发射时 当前帧大小 = 26520）
    IR: lea rax,[rbp-0x1760]   （回放时 当前帧大小 = 26328）
探针 `[AMP4]`：`栈偏移 = 变量基 = 值偏 = 20344` 三者一致 —— 槽没错；
差在 `取帧大小()`（全局 `当前帧大小`）在发射过程中会变化（块收放）。
修法：`例 节点_取址` 的简单变量分支落 `取址态[数]=1` / `取址偏[数] = 偏移 - 当前帧大小`；
      回放 L13793 已有该快照通道（刀十八），自动改用发射时刻位移。

判据：
  · tee.c / http.c 整 `.o` 相同（本刀 +2）；
  · 守卫：apetag.c / avio.c / af_astats.c / hlsproto.c / vf_bilateral.c / usmdec.c 保持 SAME。

用法：python scripts/check_ir_amp_snapshot.py [--cc qcc_zh_v2.exe]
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
    ('libavformat/tee.c', '核心锚 tee.c'),
    ('libavformat/http.c', '核心 http.c'),
    ('libavformat/apetag.c', '守卫 apetag.c'),
    ('libavformat/avio.c', '守卫 avio.c'),
    ('libavfilter/af_astats.c', '守卫 af_astats.c'),
    ('libavformat/hlsproto.c', '守卫 hlsproto.c'),
    ('libavfilter/vf_bilateral.c', '守卫 vf_bilateral.c'),
    ('libavformat/usmdec.c', '守卫 usmdec.c'),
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
    td = tempfile.mkdtemp(prefix='amps_')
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
