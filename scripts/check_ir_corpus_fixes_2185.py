# -*- coding: utf-8 -*-
"""判据：刀2185 的定向闭环（两路 -c，整 .o SHA256 相同）。

用法: python scripts/check_ir_corpus_fixes_2185.py [--cc qcc_zh_v2.exe]

覆盖：态22 成员写（`X[i].f = v`）的基是「指针数组元素」时，内层下标（态13）
的指针值载入按 legacy 推迟到外层 `pop r11` 之后。

病例：
  · _t/p22g.c —— 最小复现（循环内 `s->rows[i][j].re = v` / `.a = v`）
  · ffmpeg/libavfilter/vaf_spectrumsynth.c —— synth_window `s->fft_in[ch][y].re`
  · git/commit-graph.c —— 同族真实站点
"""
from qcc_codegen import ENV_VAR as _QCGEN
import argparse
import hashlib
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FFROOT = r'D:\qiyuan_home\corpus\FFmpeg-n6.1.1'
GITROOT = r'C:\Users\Administrator\Desktop\git-2.45.2'
FF_FLAGS = ['-I', r'D:\qiyuan_home\corpus\ffmpeg_compat.h', '-D', '_WIN32=1', '-D', 'HAVE_AV_CONFIG_H=1']
GIT_FLAGS = ['-I', os.path.join(ROOT, 'compat_prelude.h'), '-I', os.path.join(GITROOT, 'compat', 'regex'),
             '-I', GITROOT, '-D', '__STDC_VERSION__=199901L', '-D', '__GNUC__=5', '-D', '_WIN32=1',
             '-D', 'REG_STARTEND=1']

CASES = [
    (os.path.join(ROOT, '_t', 'p22g.c'), [], 'knife2185 p22g (minimal)'),
    (os.path.join(FFROOT, 'libavfilter', 'vaf_spectrumsynth.c'), FF_FLAGS, 'knife2185 vaf_spectrumsynth'),
    (os.path.join(GITROOT, 'commit-graph.c'), GIT_FLAGS, 'knife2185 git commit-graph'),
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
    tmp = os.path.join(os.environ.get('TEMP', r'C:\Windows\Temp'), 'qccfix_2185')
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
            print('[FAIL] %-28s rc=%d/%d' % (label, r1.returncode, r2.returncode))
            bad += 1
            continue
        h1 = hashlib.sha256(open(lo, 'rb').read()).hexdigest()
        h2 = hashlib.sha256(open(io_, 'rb').read()).hexdigest()
        ok = h1 == h2
        print('[%s] %-28s %s/%s' % ('PASS' if ok else 'FAIL', label, h1[:8], h2[:8]))
        if not ok:
            bad += 1
    print('=== check_ir_corpus_fixes_2185: %s (bad=%d) ===' % ('PASS' if bad == 0 else 'FAIL', bad))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
