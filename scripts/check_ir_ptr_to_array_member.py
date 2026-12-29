# -*- coding: utf-8 -*-
"""判据：`T (*p)[N]`（指向数组的指针）作结构体成员 —— 解析与元素宽元数据（刀2289）。

病灶（pin 948F80FA 修）：
  · `typedef struct Ctx { ...; int (*r)[2]; } Ctx;` 的体解析把字段当**函数指针**
    （原进=0 / 符肆=4），成员作下标基时 legacy 只给字段地址、不载指针值 ⟹ 与 IR 分叉，
    且运行期写坏结构体（af_apsyclip 崩 0xC0000005）。
  · 两条解析路径都把 `主挂`（最终元素大小）记成**整行**尺寸 ⟹ `r[i][j]` 第二维步长 = 行宽
    ⟹ `p[0][1]` 落到 +8（应 +4）。
  · 下标登记用 `表达式内重` 覆盖 `节点指元素` ⟹ IR 首维步长取最内层标量（896 vs 56 反例）。

判据三关：
  1. `_t/aptest.c`（typedef 具名标签）与 `_t/aptest2.c`（普通标签）双后端 .o 整文件一致；
  2. 两产物运行输出等于 gcc 金标准（`raw 1 2 3 4` / `idx 1 2 3 4`）；
  3. ffmpeg `libavfilter/af_apsyclip.c` 双后端 .o 整文件一致（真实语料）。
"""
from qcc_codegen import ENV_VAR as _QCGEN
import argparse
import hashlib
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXPECT = 'raw 1 2 3 4 | idx 1 2 3 4'
FF = ['-I', r'D:\qiyuan_home\corpus\ffmpeg_compat.h', '-D', '_WIN32=1',
      '-D', 'HAVE_AV_CONFIG_H=1']
FFROOT = r'D:\qiyuan_home\corpus\FFmpeg-n6.1.1'


def run(cc, env, args):
    return subprocess.run([cc] + args, capture_output=True, env=env)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(ROOT, 'qcc_zh_v2.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(ROOT, a.cc)
    if not os.path.exists(cc):
        print('[环境] 找不到编译器: %s' % cc)
        return 2
    out = os.path.join(ROOT, '_t', '_crit_ptrarr_member')
    os.makedirs(out, exist_ok=True)
    base = dict(os.environ)
    base[_QCGEN] = 'legacy'
    base['QCC_RT_PATH'] = os.path.join(ROOT, 'srclib', 'qcc_rt.c')
    for k in [k for k in base if k.startswith('QCC_DBG') or k == 'QCC_DUMP']:
        base.pop(k, None)
    ir = dict(base)
    ir[_QCGEN] = 'ir'
    bad = 0

    for name in ('aptest', 'aptest2'):
        src = os.path.join(ROOT, '_t', name + '.c')
        if not os.path.exists(src):
            print('[环境] 找不到复现 %s' % src)
            return 2
        lo = os.path.join(out, name + '.l.o')
        io_ = os.path.join(out, name + '.i.o')
        r1 = run(cc, base, [src, '-c', '-o', lo])
        r2 = run(cc, ir, [src, '-c', '-o', io_])
        if r1.returncode or r2.returncode:
            print('[FAIL] %s 编译失败 rc=%d/%d' % (name, r1.returncode, r2.returncode))
            print(r1.stderr.decode('utf-8', 'replace')[-800:])
            print(r2.stderr.decode('utf-8', 'replace')[-800:])
            return 1
        b1, b2 = open(lo, 'rb').read(), open(io_, 'rb').read()
        if b1 != b2:
            print('[FAIL] %s .o 不一致 legacy %d B (%s) / IR %d B (%s)' % (
                name, len(b1), hashlib.sha256(b1).hexdigest()[:8],
                len(b2), hashlib.sha256(b2).hexdigest()[:8]))
            bad = 1
            continue
        print('[PASS] %s .o 整文件一致 (%d B, %s)' % (
            name, len(b1), hashlib.sha256(b1).hexdigest()[:8]))
        el = os.path.join(out, name + '.l.exe')
        ei = os.path.join(out, name + '.i.exe')
        r3 = run(cc, base, [src, '-o', el])
        r4 = run(cc, ir, [src, '-o', ei])
        if r3.returncode or r4.returncode:
            print('[FAIL] %s 可执行构建失败 rc=%d/%d' % (name, r3.returncode, r4.returncode))
            return 1
        o1 = subprocess.run([el], capture_output=True).stdout.decode('utf-8', 'replace').strip()
        o2 = subprocess.run([ei], capture_output=True).stdout.decode('utf-8', 'replace').strip()
        o1 = o1.replace('\n', ' | ').replace('\r', '')
        o2 = o2.replace('\n', ' | ').replace('\r', '')
        if o1 != EXPECT or o2 != EXPECT:
            print('[FAIL] %s 运行 legacy=%r IR=%r（应为 %r）' % (name, o1, o2, EXPECT))
            bad = 1
        else:
            print('[PASS] %s 运行 legacy=%r IR=%r' % (name, o1, o2))

    fsrc = os.path.join(FFROOT, 'libavfilter', 'af_apsyclip.c')
    if os.path.exists(fsrc):
        lo = os.path.join(out, 'apsyclip.l.o')
        io_ = os.path.join(out, 'apsyclip.i.o')
        r1 = run(cc, base, [fsrc, '-c', '-o', lo] + FF)
        r2 = run(cc, ir, [fsrc, '-c', '-o', io_] + FF)
        if r1.returncode or r2.returncode:
            print('[FAIL] af_apsyclip.c 编译失败 rc=%d/%d' % (r1.returncode, r2.returncode))
            return 1
        b1, b2 = open(lo, 'rb').read(), open(io_, 'rb').read()
        if b1 != b2:
            print('[FAIL] af_apsyclip.c .o 不一致 legacy %d B (%s) / IR %d B (%s)' % (
                len(b1), hashlib.sha256(b1).hexdigest()[:8],
                len(b2), hashlib.sha256(b2).hexdigest()[:8]))
            bad = 1
        else:
            print('[PASS] af_apsyclip.c .o 整文件一致 (%d B, %s)' % (
                len(b1), hashlib.sha256(b1).hexdigest()[:8]))
    else:
        print('[跳过] 找不到 ffmpeg 语料根: %s' % FFROOT)
    return bad


if __name__ == '__main__':
    sys.exit(main())
