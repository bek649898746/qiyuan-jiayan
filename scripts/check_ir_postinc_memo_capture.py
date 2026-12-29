# -*- coding: utf-8 -*-
"""判据：`arr[j++].field op= v` 的备忘重载不得被捕获吞掉（刀2281）。

病灶（2026-12-13，pin D1AFA35C 修）：
  IR 后端在 `节点_增减` 入口开 `增减捕获`（字节进 `增减缓`，`码位` 不推进）。
  同语句第二次求值备忘命中时，分支**先发射重载 `mov rax,[__pinc_<节>]`、后清捕获**
  ⟹ 这 7 字节写进捕获缓冲后被整体丢弃 ⟹ 目标基址拿残留寄存器（右值）当索引
  ⟹ `sline[j++].flag |= 8` 写到 `sline[8]`（运行打印 `0 1`，应为 `8 1`）。
  legacy 不开捕获，故只有 IR 缺这 7 字节。

判据两关：
  1. `_t/ordsub2.c` 双后端整文件 .o 一致；
  2. 两个产物运行输出均为 `8 1`。
"""
from qcc_codegen import ENV_VAR as _QCGEN
import argparse
import hashlib
import io
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, '_t', 'ordsub2.c')
EXPECT = '8 1'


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
    out = os.path.join(ROOT, '_t', '_crit_postinc_memo')
    os.makedirs(out, exist_ok=True)
    base = dict(os.environ)
    base[_QCGEN] = 'legacy'
    base['QCC_RT_PATH'] = os.path.join(ROOT, 'srclib', 'qcc_rt.c')
    for k in [k for k in base if k.startswith('QCC_DBG') or k == 'QCC_DUMP']:
        base.pop(k, None)
    ir = dict(base)
    ir[_QCGEN] = 'ir'

    lo = os.path.join(out, 'ordsub2.l.o')
    io_ = os.path.join(out, 'ordsub2.i.o')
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

    el = os.path.join(out, 'ordsub2.l.exe')
    ei = os.path.join(out, 'ordsub2.i.exe')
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
