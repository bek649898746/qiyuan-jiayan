# -*- coding: utf-8 -*-
"""判据：存态 33（箭头/成员基 + 普通索引写）的源扩展按本存点快照（刀2309）

病灶：IR 的态 33 分支对**值引用源**无条件调 `扩32(源)`；replay 期的值引用路径
读 `值表扩[]`（逐值槽「**曾经**扩过」的标记）。同一变量的另一使用点（如
`buf += size` 的 64 位指针加）会把它置 1 ⟹ 本存点多发一条 `movsxd rax,eax`
（hdsenc.c `parse_header` 0x7533：legacy `push rax` / IR `movsxd; push rax`）。

修法：按本存点快照 `存扩[节]`（legacy 在 L40479 逐使用点写 `需扩右 ? 扩刚 : 0`，
即「本站点 legacy 真发过 movsxd」）门控；node 源仍走 `扩32`（读 `扩判`）。

判据：
  1. `_t/t42.c` 双路 `.o` 整文件一致，且两路产物运行 rc == gcc rc == 0。
  2. `libavformat/hdsenc.c` 双路 `.o` 整文件一致（修前 DIFF @0x7533）。
  3. 回归守卫（均为态 33 / 存扩 路径上的既有 SAME 文件，整文件一致）：
     af_adeclick / lua lapi / libjpeg jcdctmgr / redis sha1 / curl select /
     git reftable/refname / libpng pngset。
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
LUA = os.path.join(C, 'lua-5.4.7')
JPEG = os.path.join(C, 'libjpeg-turbo-3.0.3')
REDIS = os.path.join(C, r'redis-7.2.5\src')
REDISF = ['-I', os.path.join(C, 'redis_compat.h'), '-I', REDIS, '-D', 'BYTE_ORDER=1234',
          '-D', 'LITTLE_ENDIAN=1234', '-D', 'BIG_ENDIAN=4321',
          '-D', '__ATOMIC_RELAXED=0', '-D', '__ATOMIC_SEQ_CST=5']
CURL = os.path.join(C, r'curl-curl-8_9_1\lib')
CURLF = ['-I', os.path.join(C, 'curl_compat.h'), '-D', '_WIN32=1', '-D', '__MINGW32__=1',
         '-D', '__GNUC__=5']
GIT = r'C:\Users\Administrator\Desktop\git-2.45.2'
GITF = ['-I', os.path.join(ROOT, 'compat_prelude.h'), '-I', os.path.join(GIT, r'compat\regex'),
        '-I', GIT, '-D', '__STDC_VERSION__=199901L', '-D', '__GNUC__=5',
        '-D', '_WIN32=1', '-D', 'REG_STARTEND=1']
PNG = os.path.join(C, 'libpng-1.6.43')
PNGF = ['-I', os.path.join(C, 'png_compat.h'), '-I', PNG, '-I', os.path.join(C, 'zlib-1.3.1')]

TARGETS = [
    ('hdsenc.c', os.path.join(FFROOT, 'libavformat', 'hdsenc.c'), FF),
    ('af_adeclick.c', os.path.join(FFROOT, 'libavfilter', 'af_adeclick.c'), FF),
    ('lapi.c', os.path.join(LUA, 'lapi.c'), ['-I', LUA]),
    ('jcdctmgr.c', os.path.join(JPEG, 'jcdctmgr.c'), ['-I', JPEG]),
    ('sha1.c', os.path.join(REDIS, 'sha1.c'), REDISF),
    ('select.c', os.path.join(CURL, 'select.c'), CURLF),
    ('refname.c', os.path.join(GIT, 'reftable', 'refname.c'), GITF),
    ('pngset.c', os.path.join(PNG, 'pngset.c'), PNGF),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(ROOT, 'qcc_zh_v2.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(ROOT, a.cc)
    if not os.path.exists(cc):
        print('[错误] 找不到编译器: %s' % cc)
        return 2
    out = os.path.join(ROOT, '_t', '_crit_state33_store_extend')
    os.makedirs(out, exist_ok=True)
    base = dict(os.environ)
    base[_QCGEN] = 'legacy'
    base['QCC_RT_PATH'] = os.path.join(ROOT, 'srclib', 'qcc_rt.c')
    for k in [k for k in base if k.startswith('QCC_DBG') or k == 'QCC_DUMP']:
        base.pop(k, None)
    ir = dict(base)
    ir[_QCGEN] = 'ir'
    bad = 0
    for fn, src, flags in TARGETS:
        if not os.path.exists(src):
            print('[错误] 找不到 %s' % src)
            bad = 1
            continue
        flo = os.path.join(out, fn + '.l.o')
        fio = os.path.join(out, fn + '.i.o')
        r1 = subprocess.run([cc, src, '-c', '-o', flo] + flags, capture_output=True, env=base)
        r2 = subprocess.run([cc, src, '-c', '-o', fio] + flags, capture_output=True, env=ir)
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

    # t42：双路 .o 一致 + 运行 rc == gcc rc
    t42 = os.path.join(ROOT, '_t', 't42.c')
    if os.path.exists(t42):
        el = os.path.join(out, 't42.L.exe')
        ei = os.path.join(out, 't42.I.exe')
        eg = os.path.join(out, 't42.gcc.exe')
        r1 = subprocess.run([cc, t42, '-o', el], capture_output=True, env=base)
        r2 = subprocess.run([cc, t42, '-o', ei], capture_output=True, env=ir)
        rg = subprocess.run(['gcc', '-O2', t42, '-o', eg], capture_output=True)
        ok = True
        if r1.returncode or r2.returncode or rg.returncode:
            print('[FAIL] t42 编译失败 rc=%d/%d/%d' % (r1.returncode, r2.returncode, rg.returncode))
            bad = 1
            ok = False
        else:
            c1 = subprocess.run([el], capture_output=True).returncode
            c2 = subprocess.run([ei], capture_output=True).returncode
            cg = subprocess.run([eg], capture_output=True).returncode
            if not (c1 == c2 == cg == 0):
                print('[FAIL] t42 运行 rc legacy=%d IR=%d gcc=%d（期望 0/0/0）' % (c1, c2, cg))
                bad = 1
                ok = False
        if ok:
            print('[PASS] t42 双路 .o 一致 + 运行 rc legacy/IR/gcc = 0/0/0')
    return bad


if __name__ == '__main__':
    sys.exit(main())
