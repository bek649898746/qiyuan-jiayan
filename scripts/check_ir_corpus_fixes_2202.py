# -*- coding: utf-8 -*-
"""判据：刀2202 的定向闭环（两路 -c，整 .o SHA256 相同）。

用法: python scripts/check_ir_corpus_fixes_2202.py [--cc qcc_zh_v2.exe]

病灶：静态数组成员读（`arr[i].f`）—— legacy 先算一遍基链（偏移 0 也重算），
IR 复用 rax ⟹ 第二个成员的载值基错（读 `&arr[i].d` 的低 4 字节当 `.a`，真错码）。
治本：态27 then 支对「静态数组基（载基类1/载基数1）+ 成员偏移 0」补一遍 `IR发节点(基27)`，
与 legacy 的两遍链逐字同源。

病例：
  · _t/p29.c —— 最小复现（`arr[i].d + arr[i].a`）
  · lua/lapi.c —— 回归（同判据的既有 SAME）
"""
from qcc_codegen import ENV_VAR as _QCGEN
import argparse
import hashlib
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LUA = r'D:\qiyuan_home\corpus\lua-5.4.7'

CASES = [
    (os.path.join(ROOT, '_t', 'p29.c'), [], 'knife2202 p29 (minimal)'),
    (os.path.join(r'D:\qiyuan_home\corpus\zlib-1.3.1', 'trees.c'),
     ['-I', r'D:\qiyuan_home\corpus\zlib-1.3.1'], 'knife2202 zlib trees (regress)'),
    (os.path.join(LUA, 'lapi.c'), ['-I', LUA], 'knife2202 lua lapi (regress)'),
]


def build(cc, src, out, env, flags):
    return subprocess.run([cc, src, '-c', '-o', out] + flags, capture_output=True, env=env)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(ROOT, 'qcc_zh_v2.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(ROOT, a.cc)
    if not os.path.exists(cc):
        print('[环境] 找不到编译器: %s' % cc)
        return 2
    base = dict(os.environ)
    base[_QCGEN] = 'legacy'
    base['QCC_RT_PATH'] = os.path.join(ROOT, 'srclib', 'qcc_rt.c')
    for k in [k for k in base if k.startswith('QCC_DBG') or k == 'QCC_DUMP']:
        base.pop(k, None)
    tmp = os.path.join(os.environ.get('TEMP', r'C:\Windows\Temp'), 'qccfix_2202')
    os.makedirs(tmp, exist_ok=True)
    bad = 0
    for src, flags, label in CASES:
        if not os.path.exists(src):
            print('[MISS] %s (源不存在: %s)' % (label, src))
            bad += 1
            continue
        lo = os.path.join(tmp, 'a.o')
        io_ = os.path.join(tmp, 'b.o')
        r1 = build(cc, src, lo, base, flags)
        env2 = dict(base)
        env2[_QCGEN] = 'ir'
        r2 = build(cc, src, io_, env2, flags)
        if r1.returncode or r2.returncode:
            print('[FAIL] %-36s rc=%d/%d' % (label, r1.returncode, r2.returncode))
            bad += 1
            continue
        h1 = hashlib.sha256(open(lo, 'rb').read()).hexdigest()
        h2 = hashlib.sha256(open(io_, 'rb').read()).hexdigest()
        ok = h1 == h2
        print('[%s] %-36s %s/%s' % ('PASS' if ok else 'FAIL', label, h1[:8], h2[:8]))
        if not ok:
            bad += 1
    print('=== check_ir_corpus_fixes_2202: %s (bad=%d) ===' % ('PASS' if bad == 0 else 'FAIL', bad))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
