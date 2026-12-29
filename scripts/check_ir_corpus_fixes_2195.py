# -*- coding: utf-8 -*-
"""判据：刀2195 的定向闭环（两路 -c，整 .o SHA256 相同）。

用法: python scripts/check_ir_corpus_fixes_2195.py [--cc qcc_zh_v2.exe]

病灶：浮点目标（帧槽 9/10）+ 整数源时的宽度提升。IR 恒发 `旧挂()`（32 位
`cvtsi2sd xmm0,eax`），而 legacy `码生成浮` 的 `表达式内重 == 8` 支（L33243）发 64 位
`cvtsi2sd xmm0,rax`。`旧挂节` 的判据 `节长标||节点长性` 对 `s->pts + n`（int64 成员 + int）
两者皆假 ⟹ 32 位截断。
治本：优先读 legacy 登记期快照 `转浮长[]`（2 = 64 位 / 1 = 32 位），快照缺省时才回退旧判据。

病例：
  · _t/p28.c —— 最小复现（`float x = s->pts + n;`，int64 成员 + int）
  · ffmpeg/libavfilter/asrc_afdelaysrc.c activate
  · ffmpeg/libavdevice/lavfi.c
  · ffmpeg/libavfilter/af_astats.c（回归）
  · ffmpeg/libavfilter/vf_entropy.c（回归）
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
    (os.path.join(ROOT, '_t', 'p28.c'), [], 'knife2195 p28 (minimal)'),
    (os.path.join(FFROOT, 'libavfilter', 'asrc_afdelaysrc.c'), FF_FLAGS, 'knife2195 asrc_afdelaysrc'),
    (os.path.join(FFROOT, 'libavdevice', 'lavfi.c'), FF_FLAGS, 'knife2195 lavfi'),
    (os.path.join(FFROOT, 'libavfilter', 'af_astats.c'), FF_FLAGS, 'knife2195 af_astats (regress)'),
    (os.path.join(FFROOT, 'libavfilter', 'vf_entropy.c'), FF_FLAGS, 'knife2195 vf_entropy (regress)'),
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
    tmp = os.path.join(os.environ.get('TEMP', r'C:\Windows\Temp'), 'qccfix_2195')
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
            print('[FAIL] %-36s rc=%d/%d' % (label, r1.returncode, r2.returncode))
            bad += 1
            continue
        h1 = hashlib.sha256(open(lo, 'rb').read()).hexdigest()
        h2 = hashlib.sha256(open(io_, 'rb').read()).hexdigest()
        ok = h1 == h2
        print('[%s] %-36s %s/%s' % ('PASS' if ok else 'FAIL', label, h1[:8], h2[:8]))
        if not ok:
            bad += 1
    print('=== check_ir_corpus_fixes_2195: %s (bad=%d) ===' % ('PASS' if bad == 0 else 'FAIL', bad))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
