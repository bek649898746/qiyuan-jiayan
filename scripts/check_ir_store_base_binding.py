# -*- coding: utf-8 -*-
"""判据：写目标基名的解析期绑定优先（块内同名遮蔽污染，刀2290）。

病灶（pin 3FFAFA73 修）：
  `index[nb_clips++] = i` 的索引子树 生成后 `覆盖名F` 停在索引里的名字上；随后
  `查变量 / 变量指元素 / 变量数组` 走「块区间」启发式可见性 —— 同一函数里更早的
  `const unsigned index`（块内同名遮蔽，块已退出）在空块/末块边界上被误判仍可见，
  legacy 于是把 `index` 当标量（指元素=0）、整条**写被丢弃**（af_adeclick `detect_clips`
  只求值 nb_clips++ 不落存）。IR 侧登记期查到了形参 ⟹ 两边分叉（且 legacy 是真错码）。

修法：写目标路径在 `码生成(子1[名一])`（索引）之后、`查变量(变节)` 之前，重新
`绑到(子0[名一])` —— 用 C11 6.2.1p7 的解析期绑定（`节绑[]`），遮蔽与作用域由解析期权威。

判据三关：
  1. `_t/t3.c`（遮蔽 + 后续 `index[nb2++]=i`）双后端 .o 一致，运行 = gcc 金标准；
  2. `_t/t4.c`（块内用遮蔽名写 h[index]，块外用形参 index 写）双后端 .o 一致，运行一致；
  3. ffmpeg `libavfilter/af_adeclick.c` 双后端 .o 整文件一致（真实语料）。
"""
from qcc_codegen import ENV_VAR as _QCGEN
import argparse
import hashlib
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CASES = [
    ('t3', 'r=4 a=1 3 5 7'),
    ('t4', 'r=3 a=1 3 5 h=1 1 1 1 1 1'),
]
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
    out = os.path.join(ROOT, '_t', '_crit_store_base_bind')
    os.makedirs(out, exist_ok=True)
    base = dict(os.environ)
    base[_QCGEN] = 'legacy'
    base['QCC_RT_PATH'] = os.path.join(ROOT, 'srclib', 'qcc_rt.c')
    for k in [k for k in base if k.startswith('QCC_DBG') or k == 'QCC_DUMP']:
        base.pop(k, None)
    ir = dict(base)
    ir[_QCGEN] = 'ir'
    bad = 0

    for name, expect in CASES:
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
        if o1 != expect or o2 != expect:
            print('[FAIL] %s 运行 legacy=%r IR=%r（应为 %r）' % (name, o1, o2, expect))
            bad = 1
        else:
            print('[PASS] %s 运行 legacy=%r IR=%r' % (name, o1, o2))

    fsrc = os.path.join(FFROOT, 'libavfilter', 'af_adeclick.c')
    if os.path.exists(fsrc):
        lo = os.path.join(out, 'adeclick.l.o')
        io_ = os.path.join(out, 'adeclick.i.o')
        r1 = run(cc, base, [fsrc, '-c', '-o', lo] + FF)
        r2 = run(cc, ir, [fsrc, '-c', '-o', io_] + FF)
        if r1.returncode or r2.returncode:
            print('[FAIL] af_adeclick.c 编译失败 rc=%d/%d' % (r1.returncode, r2.returncode))
            return 1
        b1, b2 = open(lo, 'rb').read(), open(io_, 'rb').read()
        if b1 != b2:
            print('[FAIL] af_adeclick.c .o 不一致 legacy %d B (%s) / IR %d B (%s)' % (
                len(b1), hashlib.sha256(b1).hexdigest()[:8],
                len(b2), hashlib.sha256(b2).hexdigest()[:8]))
            bad = 1
        else:
            print('[PASS] af_adeclick.c .o 整文件一致 (%d B, %s)' % (
                len(b1), hashlib.sha256(b1).hexdigest()[:8]))
    else:
        print('[跳过] 找不到 ffmpeg 语料根: %s' % FFROOT)
    return bad


if __name__ == '__main__':
    sys.exit(main())
