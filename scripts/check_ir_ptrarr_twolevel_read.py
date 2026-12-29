# -*- coding: utf-8 -*-
"""判据：成员指针数组 `T *p[N]` 的**两级下标读**（刀2294）。

病灶（legacy 真错码，gcc 金标准）：
  `struct S { T *p[3]; }` 的 `s.p[i][j]`：
    · 外层索引被加在**槽地址**上（缺「先载 p[i] 的指针值」）；
    · 外层步长取「数组元素尺寸（指针 8B）」而不是 `sizeof(T)`。
  对 `double *p[N]` 两者恰好同为 8 ⟹ 只暴露「缺载」（`_t/t23.c` 基线输出 1200/120000/12000000，gcc 450/600/750）；
  对 `float *p[N]` 则连步长/载宽都错（`_t/t24.c` 基线同错，gcc 450/600/750）。
  二维数组 `p[32][3]` 的 `p[i]` 是**行地址**（C 6.3.2.1 退化），不属于本族 ⟹ 必须排除（vf_fftdnoiz）。

修法（只收「一维 + 指针字段 + 浮点 pointee」）：
  基 是成员/箭头、字段 `末凶一 && 字段是否指 && 终捌指 && 域行数[1]==0`
  ⟹ 元素 = 指针、pointee 宽 = 字段指元素（8=double / 4=float）：
    · legacy：`元浮一`（元素按浮点载）+ `长卯/上薄 = pointee`（外层步长）+ `码生成内存指`（外层先载指针值）；
    · IR：内层 `值指位=1`（延迟指针载）；外层 `素宽=pointee`、`浮性=2/1`。

判据三道关：
  1. `_t/t23.c`（double*）双后端 `.o` 整文件一致，且两产物运行 == gcc（`450 600 750`）；
  2. `_t/t24.c`（float*）同上（同时守 gcc 金标准与单/双精度载宽）；
  3. 真实语料 `vf_geq.c` / `vf_fftfilt.c` 双后端 `.o` 整文件一致；`vf_fftdnoiz.c`
     （二维指针数组 `float *buffer[32][3]`）保持整文件一致 —— 反向守门，防「行地址被当指针元素」。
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
EXPECT = '450 600 750'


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
    out = os.path.join(ROOT, '_t', '_crit_ptrarr_twolevel')
    os.makedirs(out, exist_ok=True)
    base = dict(os.environ)
    base[_QCGEN] = 'legacy'
    base['QCC_RT_PATH'] = os.path.join(ROOT, 'srclib', 'qcc_rt.c')
    for k in [k for k in base if k.startswith('QCC_DBG') or k == 'QCC_DUMP']:
        base.pop(k, None)
    ir = dict(base)
    ir[_QCGEN] = 'ir'
    bad = 0

    def dual_run(name):
        nonlocal bad
        src = os.path.join(ROOT, '_t', name + '.c')
        if not os.path.exists(src):
            print('[环境] 找不到复现: %s' % src)
            return 2
        lo = os.path.join(out, name + '.l.o')
        io_ = os.path.join(out, name + '.i.o')
        r1 = subprocess.run([cc, src, '-c', '-o', lo], capture_output=True, env=base)
        r2 = subprocess.run([cc, src, '-c', '-o', io_], capture_output=True, env=ir)
        if r1.returncode or r2.returncode:
            print('[FAIL] %s 编译失败 rc=%d/%d' % (name, r1.returncode, r2.returncode))
            print((r1.stderr + r2.stderr).decode('utf-8', 'replace')[-800:])
            bad = 1
            return 1
        b1, b2 = open(lo, 'rb').read(), open(io_, 'rb').read()
        if b1 != b2:
            print('[FAIL] %s .o 不一致 legacy %d B (%s) / IR %d B (%s)' % (
                name, len(b1), hashlib.sha256(b1).hexdigest()[:8],
                len(b2), hashlib.sha256(b2).hexdigest()[:8]))
            bad = 1
        else:
            print('[PASS] %s .o 整文件一致 (%d B, %s)' % (
                name, len(b1), hashlib.sha256(b1).hexdigest()[:8]))
        el = os.path.join(out, name + '.l.exe')
        ei = os.path.join(out, name + '.i.exe')
        r3 = subprocess.run([cc, src, '-o', el], capture_output=True, env=base)
        r4 = subprocess.run([cc, src, '-o', ei], capture_output=True, env=ir)
        if r3.returncode or r4.returncode:
            print('[FAIL] %s 可执行构建失败 rc=%d/%d' % (name, r3.returncode, r4.returncode))
            bad = 1
            return 1
        o1 = norm(subprocess.run([el], capture_output=True).stdout)
        o2 = norm(subprocess.run([ei], capture_output=True).stdout)
        if o1 != EXPECT or o2 != EXPECT:
            print('[FAIL] %s 运行 legacy=%r IR=%r（应为 %r）' % (name, o1, o2, EXPECT))
            bad = 1
        else:
            print('[PASS] %s 运行 legacy == IR == gcc（%r）' % (name, o1))
        return 0

    if dual_run('t23') == 2:
        return 2
    if dual_run('t24') == 2:
        return 2

    for fn in ('vf_geq.c', 'vf_fftfilt.c', 'vf_fftdnoiz.c'):
        fsrc = os.path.join(FFROOT, 'libavfilter', fn)
        if not os.path.exists(fsrc):
            print('[跳过] 找不到 ffmpeg 语料根 %s' % FFROOT)
            break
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
