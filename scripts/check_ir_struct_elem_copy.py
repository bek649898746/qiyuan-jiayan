# -*- coding: utf-8 -*-
"""判据：结构体元素赋值（`x.items[j] = y.items[i]`）必须整块拷贝（刀2282）。

病灶（2026-12-13，pin 2283 修）：
  legacy 的「嵌套基下标写」在元素宽 > 8 时没有整块拷贝路径，落最后 `前序`（4 字节存）
  ⟹ `files->items.items[j++] = files->items.items[i];` 只把源地址低 32 位写进目标
  （`_t/copystmt4.c` 修前 legacy 打印垃圾、gcc 正确；数组元素内容丢失）。
  IR 侧同一语句经态11/态33 重放，顺序与宽度也各有分叉。

判据两关：
  1. `_t/copystmt4.c` 双后端整文件 .o 一致；
  2. 两个产物运行输出均为 `two 12 1`（gcc 金标准）。
"""
from qcc_codegen import ENV_VAR as _QCGEN
import argparse
import hashlib
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, '_t', 'copystmt4.c')
EXPECT = 'two 12 1'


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
    out = os.path.join(ROOT, '_t', '_crit_struct_elem')
    os.makedirs(out, exist_ok=True)
    base = dict(os.environ)
    base[_QCGEN] = 'legacy'
    base['QCC_RT_PATH'] = os.path.join(ROOT, 'srclib', 'qcc_rt.c')
    for k in [k for k in base if k.startswith('QCC_DBG') or k == 'QCC_DUMP']:
        base.pop(k, None)
    ir = dict(base)
    ir[_QCGEN] = 'ir'

    lo = os.path.join(out, 'copystmt4.l.o')
    io_ = os.path.join(out, 'copystmt4.i.o')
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

    el = os.path.join(out, 'copystmt4.l.exe')
    ei = os.path.join(out, 'copystmt4.i.exe')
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
