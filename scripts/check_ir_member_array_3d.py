# -*- coding: utf-8 -*-
"""判据：成员数组字段的多维下标逐层行宽（刀2307）。

病灶：`struct S { T a[2][5][7]; }` 的 `a[i][j][k]` 注册期 `素宽` 对第 2/3 层取
`表达式内重(基)` = 最内层元素宽（88）⟹ IR `imul 88`；legacy 用 `域行数[1]=616` /
`域行数[2]=88`（vf_nnedi `filter_slice` 0xa95f：L `mov r9d,0x268` / I `0x58`）。
修法：把 `域行数[d]`（d = 本节点到成员字段之间消费的维数）写进 `素13`；
只对非指针数组字段（指针数组另有 刀1296/2294 的宽外13 支）。

判据：
  1. `_t/t39.c`（88B 元素 3D 成员数组）双后端 `.o` 一致，运行 == gcc（`88 123 46 100`）；
  2. `libavfilter/vf_nnedi.c` 双后端 `.o` 整文件一致（修前 DIFF）；
  3. 回归守门：最近几刀的翻绿文件与敏感文件。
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


def norm(b):
    return b.decode('utf-8', 'replace').replace('\r\n', '\n').replace('\r', '\n').strip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(ROOT, 'qcc_zh_v2.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(ROOT, a.cc)
    if not os.path.exists(cc):
        print('[环境] 找不到编译器: %s' % cc)
        return 2
    out = os.path.join(ROOT, '_t', '_crit_member_array_3d')
    os.makedirs(out, exist_ok=True)
    base = dict(os.environ)
    base[_QCGEN] = 'legacy'
    base['QCC_RT_PATH'] = os.path.join(ROOT, 'srclib', 'qcc_rt.c')
    for k in [k for k in base if k.startswith('QCC_DBG') or k == 'QCC_DUMP']:
        base.pop(k, None)
    ir = dict(base)
    ir[_QCGEN] = 'ir'
    bad = 0

    # 1) minimal repro
    src = os.path.join(ROOT, '_t', 't39.c')
    lo = os.path.join(out, 't39.l.o')
    io_ = os.path.join(out, 't39.i.o')
    r1 = subprocess.run([cc, src, '-c', '-o', lo], capture_output=True, env=base)
    r2 = subprocess.run([cc, src, '-c', '-o', io_], capture_output=True, env=ir)
    if r1.returncode or r2.returncode:
        print('[FAIL] t39 编译失败 rc=%d/%d' % (r1.returncode, r2.returncode))
        bad = 1
    else:
        b1, b2 = open(lo, 'rb').read(), open(io_, 'rb').read()
        if b1 != b2:
            print('[FAIL] t39 .o 不一致 %s / %s' % (
                hashlib.sha256(b1).hexdigest()[:8], hashlib.sha256(b2).hexdigest()[:8]))
            bad = 1
        else:
            print('[PASS] t39 .o 整文件一致 (%d B, %s)' % (len(b1), hashlib.sha256(b1).hexdigest()[:8]))
    el = os.path.join(out, 't39.l.exe')
    ei = os.path.join(out, 't39.i.exe')
    r3 = subprocess.run([cc, src, '-o', el], capture_output=True, env=base)
    r4 = subprocess.run([cc, src, '-o', ei], capture_output=True, env=ir)
    if r3.returncode or r4.returncode:
        print('[FAIL] t39 可执行构建失败 rc=%d/%d' % (r3.returncode, r4.returncode))
        bad = 1
    else:
        o1 = norm(subprocess.run([el], capture_output=True).stdout)
        o2 = norm(subprocess.run([ei], capture_output=True).stdout)
        if o1 != '88 123 46 100' or o2 != '88 123 46 100':
            print('[FAIL] t39 运行 legacy=%r IR=%r（应为 %r）' % (o1, o2, '88 123 46 100'))
            bad = 1
        else:
            print('[PASS] t39 运行 legacy == IR == gcc（%r）' % o1)

    files = ('vf_nnedi.c', 'af_crossfeed.c', 'vf_ssim360.c', 'vf_geq.c', 'f_drawgraph.c',
             'af_mcompand.c', 'vf_curves.c', 'vf_lut3d.c', 'vf_tmidequalizer.c',
             'vf_amplify.c', 'setpts.c', 'vf_fftdnoiz.c', 'avf_showspatial.c', 'vf_signature.c')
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
