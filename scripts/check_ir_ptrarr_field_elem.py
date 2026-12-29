# -*- coding: utf-8 -*-
"""判据：指针数组字段的元素是「指针值」，不是二维数组行（刀2303）。

病灶：`JBLOCKROW dummy_buffer[N]`（JBLOCK 的指针数组）的 `dummy_buffer[i]` 是
**指针值**（8B），legacy 的成员基二维行退化判据只看 `域行数[0] > 表达式内重` ⟹
把它误判成「行」⟹ 态13 登记 `解引=0` ⟹ IR 回放只算地址、不载入：
  · libjpeg jctrans.c `compress_output`、jccoefct.c `compress_data`、
    jdcoefct.c `decompress_onepass` 的 `MCU_buffer[blkn] = coef->dummy_buffer[blkn];`
修法：二维行退化分支加 `!字段是否指(宿, 名)` —— 字段元素本身是指针时，元素是值，
不得按行退化（char[N][M] 等真数组行仍保持 解引=0）。

判据：
  1. `_t/t31.c` 双后端 `.o` 一致且运行 == gcc（`9 1`）；
  2. libjpeg `jctrans.c` / `jccoefct.c` / `jdcoefct.c` 双后端 `.o` 整文件一致（修前 DIFF）；
  3. 回归守门：libpng pngset/pngwutil、ffmpeg f_drawgraph / vf_geq / af_mcompand、t30。
"""
from qcc_codegen import ENV_VAR as _QCGEN
import argparse
import hashlib
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
C = r'D:\qiyuan_home\corpus'
JPEG = os.path.join(C, 'libjpeg-turbo-3.0.3')
PNG = os.path.join(C, 'libpng-1.6.43')
PNG_FLAGS = ['-I', os.path.join(C, 'png_compat.h'), '-I', PNG, '-I', os.path.join(C, 'zlib-1.3.1')]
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
    out = os.path.join(ROOT, '_t', '_crit_ptrarr_field')
    os.makedirs(out, exist_ok=True)
    base = dict(os.environ)
    base[_QCGEN] = 'legacy'
    base['QCC_RT_PATH'] = os.path.join(ROOT, 'srclib', 'qcc_rt.c')
    for k in [k for k in base if k.startswith('QCC_DBG') or k == 'QCC_DUMP']:
        base.pop(k, None)
    ir = dict(base)
    ir[_QCGEN] = 'ir'
    bad = 0

    for name, expect in (('t31', '9 1'), ('t30', 'abc xyz')):
        src = os.path.join(ROOT, '_t', name + '.c')
        lo = os.path.join(out, name + '.l.o')
        io_ = os.path.join(out, name + '.i.o')
        r1 = subprocess.run([cc, src, '-c', '-o', lo], capture_output=True, env=base)
        r2 = subprocess.run([cc, src, '-c', '-o', io_], capture_output=True, env=ir)
        if r1.returncode or r2.returncode:
            print('[FAIL] %s 编译失败 rc=%d/%d' % (name, r1.returncode, r2.returncode))
            bad = 1
            continue
        b1, b2 = open(lo, 'rb').read(), open(io_, 'rb').read()
        if b1 != b2:
            print('[FAIL] %s .o 不一致 %s / %s' % (
                name, hashlib.sha256(b1).hexdigest()[:8], hashlib.sha256(b2).hexdigest()[:8]))
            bad = 1
        else:
            print('[PASS] %s .o 整文件一致 (%d B, %s)' % (name, len(b1), hashlib.sha256(b1).hexdigest()[:8]))
        el = os.path.join(out, name + '.l.exe')
        ei = os.path.join(out, name + '.i.exe')
        r3 = subprocess.run([cc, src, '-o', el], capture_output=True, env=base)
        r4 = subprocess.run([cc, src, '-o', ei], capture_output=True, env=ir)
        if r3.returncode or r4.returncode:
            print('[FAIL] %s 可执行构建失败 rc=%d/%d' % (name, r3.returncode, r4.returncode))
            bad = 1
            continue
        o1 = norm(subprocess.run([el], capture_output=True).stdout)
        o2 = norm(subprocess.run([ei], capture_output=True).stdout)
        if o1 != expect or o2 != expect:
            print('[FAIL] %s 运行 legacy=%r IR=%r（应为 %r）' % (name, o1, o2, expect))
            bad = 1
        else:
            print('[PASS] %s 运行 legacy == IR == gcc（%r）' % (name, o1))

    cases = [
        (os.path.join(JPEG, 'jctrans.c'), ['-I', JPEG]),
        (os.path.join(JPEG, 'jccoefct.c'), ['-I', JPEG]),
        (os.path.join(JPEG, 'jdcoefct.c'), ['-I', JPEG]),
        (os.path.join(PNG, 'pngset.c'), PNG_FLAGS),
        (os.path.join(PNG, 'pngwutil.c'), PNG_FLAGS),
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
