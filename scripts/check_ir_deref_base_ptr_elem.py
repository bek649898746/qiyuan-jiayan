# -*- coding: utf-8 -*-
"""判据：`(*pp)[i]`（pp 为 `T ***`）元素是 `T *`（8 字节指针），必须载 8 字节值（刀2286）。

病灶（pin 8555C8E3 修）：
  legacy 的 C132 支（下标基是显式解引用）用 `堆次/表达式内重` 得结构体尺寸（本复现 68），
  载宽选择只认 4/2/1/8 ⟹ 68 落 `移寄存器内存`（4 字节，指针截断）；
  IR 侧登记 素宽=68 ⟹ 态13 `素G > 8` 只推地址。两侧都把指针元素当成结构体值。
  C 语义：`(*pp)` 是 `T **` ⟹ `[i]` 是 `T *`（指针），元素宽恒 8。
  修法：`表达式指深(基) >= 2 ⟹ 素宽/宽伍 = 8`（登记侧 + C132 发射侧）。

判据两关：
  1. `_t/tripleptr.c` 双后端整文件 .o 一致；
  2. 两个产物运行输出均为 `1`（gcc 金标准）。
"""
from qcc_codegen import ENV_VAR as _QCGEN
import argparse
import hashlib
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, '_t', 'tripleptr.c')
EXPECT = '1'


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
    if not os.path.exists(SRC):
        print('[环境] 找不到复现: %s' % SRC)
        return 2
    out = os.path.join(ROOT, '_t', '_crit_deref_elem')
    os.makedirs(out, exist_ok=True)
    base = dict(os.environ)
    base[_QCGEN] = 'legacy'
    base['QCC_RT_PATH'] = os.path.join(ROOT, 'srclib', 'qcc_rt.c')
    for k in [k for k in base if k.startswith('QCC_DBG') or k == 'QCC_DUMP']:
        base.pop(k, None)
    ir = dict(base)
    ir[_QCGEN] = 'ir'

    lo = os.path.join(out, 'tripleptr.l.o')
    io_ = os.path.join(out, 'tripleptr.i.o')
    r1 = run(cc, base, [SRC, '-c', '-o', lo])
    r2 = run(cc, ir, [SRC, '-c', '-o', io_])
    if r1.returncode or r2.returncode:
        print('[FAIL] 编译失败 rc=%d/%d' % (r1.returncode, r2.returncode))
        print(r1.stderr.decode('utf-8', 'replace')[-800:])
        print(r2.stderr.decode('utf-8', 'replace')[-800:])
        return 1
    b1, b2 = open(lo, 'rb').read(), open(io_, 'rb').read()
    if b1 != b2:
        print('[FAIL] .o 不一致: legacy %d B (%s) / IR %d B (%s)' % (
            len(b1), hashlib.sha256(b1).hexdigest()[:8],
            len(b2), hashlib.sha256(b2).hexdigest()[:8]))
        return 1
    print('[PASS] .o 整文件一致 (%d B, %s)' % (len(b1), hashlib.sha256(b1).hexdigest()[:8]))

    el = os.path.join(out, 'tripleptr.l.exe')
    ei = os.path.join(out, 'tripleptr.i.exe')
    r3 = run(cc, base, [SRC, '-o', el])
    r4 = run(cc, ir, [SRC, '-o', ei])
    if r3.returncode or r4.returncode:
        print('[FAIL] 可执行构建失败 rc=%d/%d' % (r3.returncode, r4.returncode))
        return 1
    o1 = subprocess.run([el], capture_output=True).stdout.decode('utf-8', 'replace').strip()
    o2 = subprocess.run([ei], capture_output=True).stdout.decode('utf-8', 'replace').strip()
    if o1 != EXPECT or o2 != EXPECT:
        print('[FAIL] 运行值 legacy=%r IR=%r（应为 %r）' % (o1, o2, EXPECT))
        return 1
    print('[PASS] 运行值 legacy=%r IR=%r' % (o1, o2))
    return 0


if __name__ == '__main__':
    sys.exit(main())
