# -*- coding: utf-8 -*-
"""判据：多级指针变量的下标元素 = 指针 8B（刀2302）。

病灶：`char **p; p[i]` 的元素是 `char*`（8 字节），legacy 的值路径按
`变量元素(名)`（= pointee 尺寸 1）定步长与载宽 ⟹ `imul 1` + `movzx eax, byte [rax]`，
而 IR 按 8 字节指针载入（gcc 语义也是 8 字节）⟹ DIFF，且 legacy 真错值。
  · libpng pngset.c `png_set_pCAL` / pngwutil.c `png_write_pCAL` 的 `params[i]`。
修法（结构性）：`节点_下标` 的指针变量基分支，`元素尺寸` 在 `变量指深查(名) >= 2`
且无本次显式转型标注时强制为 8（去掉一级仍是指针）；与刀2246/刀380 同源。

判据：
  1. `_t/t30.c` 双后端 `.o` 一致且运行 == gcc（`abc xyz`）；
  2. libpng `pngset.c` / `pngwutil.c` 双后端 `.o` 整文件一致（修前 DIFF）；
  3. 回归守门：libjpeg jcapimin.c / jcmarker.c（既有 SAME 的指针密集文件）+ ffmpeg
     f_drawgraph / vf_geq / af_mcompand。
"""
from qcc_codegen import ENV_VAR as _QCGEN
import argparse
import hashlib
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
C = r'D:\qiyuan_home\corpus'
PNG = os.path.join(C, 'libpng-1.6.43')
PNG_FLAGS = ['-I', os.path.join(C, 'png_compat.h'), '-I', PNG, '-I', os.path.join(C, 'zlib-1.3.1')]
JPEG = os.path.join(C, 'libjpeg-turbo-3.0.3')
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
    out = os.path.join(ROOT, '_t', '_crit_ptrindex')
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
    src = os.path.join(ROOT, '_t', 't30.c')
    lo = os.path.join(out, 't30.l.o')
    io_ = os.path.join(out, 't30.i.o')
    r1 = subprocess.run([cc, src, '-c', '-o', lo], capture_output=True, env=base)
    r2 = subprocess.run([cc, src, '-c', '-o', io_], capture_output=True, env=ir)
    if r1.returncode or r2.returncode:
        print('[FAIL] t30 编译失败 rc=%d/%d' % (r1.returncode, r2.returncode))
        bad = 1
    else:
        b1, b2 = open(lo, 'rb').read(), open(io_, 'rb').read()
        if b1 != b2:
            print('[FAIL] t30 .o 不一致 %s / %s' % (
                hashlib.sha256(b1).hexdigest()[:8], hashlib.sha256(b2).hexdigest()[:8]))
            bad = 1
        else:
            print('[PASS] t30 .o 整文件一致 (%d B, %s)' % (len(b1), hashlib.sha256(b1).hexdigest()[:8]))
    el = os.path.join(out, 't30.l.exe')
    ei = os.path.join(out, 't30.i.exe')
    r3 = subprocess.run([cc, src, '-o', el], capture_output=True, env=base)
    r4 = subprocess.run([cc, src, '-o', ei], capture_output=True, env=ir)
    if r3.returncode or r4.returncode:
        print('[FAIL] t30 可执行构建失败 rc=%d/%d' % (r3.returncode, r4.returncode))
        bad = 1
    else:
        o1 = norm(subprocess.run([el], capture_output=True).stdout)
        o2 = norm(subprocess.run([ei], capture_output=True).stdout)
        if o1 != 'abc xyz' or o2 != 'abc xyz':
            print('[FAIL] t30 运行 legacy=%r IR=%r（应为 %r）' % (o1, o2, 'abc xyz'))
            bad = 1
        else:
            print('[PASS] t30 运行 legacy == IR == gcc（%r）' % o1)

    cases = [
        (os.path.join(PNG, 'pngset.c'), PNG_FLAGS),
        (os.path.join(PNG, 'pngwutil.c'), PNG_FLAGS),
        (os.path.join(JPEG, 'jcapimin.c'), ['-I', JPEG]),
        (os.path.join(JPEG, 'jcmarker.c'), ['-I', JPEG]),
        (os.path.join(FFROOT, 'libavfilter', 'f_drawgraph.c'), FF),
        (os.path.join(FFROOT, 'libavfilter', 'vf_geq.c'), FF),
        (os.path.join(FFROOT, 'libavfilter', 'af_mcompand.c'), FF),
    ]
    for fsrc, flags in cases:
        name = os.path.basename(fsrc)
        if not os.path.exists(fsrc):
            print('[跳过] 找不到 %s' % fsrc)
            continue
        flo = os.path.join(out, name + '.l.o')
        fio = os.path.join(out, name + '.i.o')
        r1 = subprocess.run([cc, fsrc, '-c', '-o', flo] + flags, capture_output=True, env=base)
        r2 = subprocess.run([cc, fsrc, '-c', '-o', fio] + flags, capture_output=True, env=ir)
        if r1.returncode or r2.returncode:
            print('[FAIL] %s 编译失败 rc=%d/%d' % (name, r1.returncode, r2.returncode))
            bad = 1
            continue
        b1, b2 = open(flo, 'rb').read(), open(fio, 'rb').read()
        if b1 != b2:
            print('[FAIL] %s .o 不一致 legacy %d B (%s) / IR %d B (%s)' % (
                name, len(b1), hashlib.sha256(b1).hexdigest()[:8],
                len(b2), hashlib.sha256(b2).hexdigest()[:8]))
            bad = 1
        else:
            print('[PASS] %s .o 整文件一致 (%d B, %s)' % (
                name, len(b1), hashlib.sha256(b1).hexdigest()[:8]))
    return bad


if __name__ == '__main__':
    sys.exit(main())
