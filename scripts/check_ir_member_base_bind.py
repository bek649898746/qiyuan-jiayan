# -*- coding: utf-8 -*-
"""判据：成员/箭头 的基名按「解析期绑定」解析（刀2312）

病灶（最小复现 `_t/t43.c`，ffmpeg `libavfilter/af_aiir.c` 同形）：
    for (n = 0; n < in->nb_samples; n++) { const double in = src[n] * ig; ... }
条件里的 `in` 在 C 语义上属于 for 外层（指向 AVFrame），但
  · `例 节点_成员` 的简单分支按块区间启发式 `查变量("in")` 命中循环体内同名
    `double in`（未初始化槽）⟹ 基址取 4 字节垃圾，编译产物运行 0xC0000005；
  · `节点浮性` 的成员分支递归基的浮性，同样按名命中 `double in` ⟹ 整个
    `n < nb_samples` 被送进浮点通道（legacy `comisd` 前缺 `cvtsi2sd`）。
修法（根治）：`绑到` 只认「名字相符」的解析期绑定（节绑 默认 0，须排除 0 号哨兵）；
新增 `节点绑定条`，`序七(节点_变量)` 优先用它；`节点浮性` 入口 `绑到(节)`；
`例 节点_成员` 简单分支在取基名前 `绑到(子0)`。

判据：
  1. `_t/t43.c` / `_t/t43m.c` 双路 `.o` 整文件一致；t43m 运行 legacy / gcc 均 8。
  2. `af_aiir.c`、`af_afftdn.c` 整文件一致（修前 DIFF @0xe44d / @0xd00d）。
  3. 回归守卫（含成员/箭头读与同名遮蔽的既有 SAME 文件）：
     af_aresample / af_dynaudnorm / merged(git reftable) / ldo(lua) /
     jdmainct(libjpeg) / pngread(libpng) / select(curl)。
"""
from qcc_codegen import ENV_VAR as _QCGEN
import argparse
import hashlib
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
C = r'D:\qiyuan_home\corpus'
FFROOT = os.path.join(C, 'FFmpeg-n6.1.1')
FF = ['-I', os.path.join(C, 'ffmpeg_compat.h'), '-D', '_WIN32=1', '-D', 'HAVE_AV_CONFIG_H=1']
LUA = os.path.join(C, 'lua-5.4.7')
JPEG = os.path.join(C, 'libjpeg-turbo-3.0.3')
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
    ('t43.c', os.path.join(ROOT, '_t', 't43.c'), []),
    ('t43m.c', os.path.join(ROOT, '_t', 't43m.c'), []),
    ('af_aiir.c', os.path.join(FFROOT, 'libavfilter', 'af_aiir.c'), FF),
    ('af_afftdn.c', os.path.join(FFROOT, 'libavfilter', 'af_afftdn.c'), FF),
    ('af_aresample.c', os.path.join(FFROOT, 'libavfilter', 'af_aresample.c'), FF),
    ('af_dynaudnorm.c', os.path.join(FFROOT, 'libavfilter', 'af_dynaudnorm.c'), FF),
    ('merged.c', os.path.join(GIT, 'reftable', 'merged.c'), GITF),
    ('ldo.c', os.path.join(LUA, 'ldo.c'), ['-I', LUA]),
    ('jdmainct.c', os.path.join(JPEG, 'jdmainct.c'), ['-I', JPEG]),
    ('pngread.c', os.path.join(PNG, 'pngread.c'), PNGF),
    ('select.c', os.path.join(CURL, 'select.c'), CURLF),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(ROOT, 'qcc_zh_v2.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(ROOT, a.cc)
    if not os.path.exists(cc):
        print('[错误] 找不到编译器: %s' % cc)
        return 2
    out = os.path.join(ROOT, '_t', '_crit_member_base_bind')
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
    # 运行检查：t43m 的 probe 应为 8（legacy 语义；IR 的 -o 走另一条链接路径，这里只测 legacy）
    exe = os.path.join(out, 't43m.exe')
    r = subprocess.run([cc, os.path.join(ROOT, '_t', 't43m.c'), '-o', exe], capture_output=True, env=base)
    if r.returncode == 0 and os.path.exists(exe):
        rr = subprocess.run([exe], capture_output=True)
        txt = (rr.stdout or b'').decode('utf-8', 'replace').strip()
        if txt.endswith('probe=8') and rr.returncode == 0:
            print('[PASS] t43m 运行 legacy: %s' % txt)
        else:
            print('[FAIL] t43m 运行 legacy: rc=%d %r' % (rr.returncode, txt))
            bad = 1
    else:
        print('[FAIL] t43m 链接失败 rc=%d' % r.returncode)
        bad = 1
    return bad


if __name__ == '__main__':
    sys.exit(main())
