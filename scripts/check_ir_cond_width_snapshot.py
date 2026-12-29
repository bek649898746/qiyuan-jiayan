# -*- coding: utf-8 -*-
"""条件跳宽度 首遍快照回归（刀2120）。

病灶：`若 (cur[1][0])` 的宽度判据 `表达式是否长` 依赖 `变量元素`（走 `变量码生成可见`）。
IR 的**首遍**（静默发=1）在 legacy 发射支里只发 `测试64/测寄存器`，**不落 `条长[]` 快照**；
L1 回放期再算 `表达式是否长` 时，词法上下文（值序/旁得）是陈旧值 ⟹ `变量元素(cur)` 返 4 而非 8
⟹ `test eax`（32 位）而 legacy 是 `test rax`（64 位）。

判据：下列文件 legacy 与 IR 的 `.o` SHA256 相同 ——
  · `git.c`（`handle_options` 的 `if (cur[1][0])`）
  · `git/builtin/checkout.c`、`git/environment.c`、`git/builtin/cat-file.c`（回归守卫）

用法：python scripts/check_ir_cond_width_snapshot.py [--cc qcc_zh_v2.exe]
"""
from qcc_codegen import ENV_VAR as _QCGEN
import argparse
import hashlib
import os
import subprocess
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GIT = os.environ.get('GIT_SRC') or r'C:\Users\Administrator\Desktop\git-2.45.2'
FLAGS_GIT = ['-I', os.path.join(REPO, 'compat_prelude.h'), '-I', os.path.join(GIT, 'compat', 'regex'),
             '-I', GIT, '-D', '__STDC_VERSION__=199901L', '-D', '__GNUC__=5',
             '-D', '_WIN32=1', '-D', 'REG_STARTEND=1']

CASES = [
    ('git.c', os.path.join(GIT, 'git.c'), FLAGS_GIT),
    ('git/builtin/checkout.c', os.path.join(GIT, 'builtin', 'checkout.c'), FLAGS_GIT),
    ('git/environment.c', os.path.join(GIT, 'environment.c'), FLAGS_GIT),
    ('git/builtin/cat-file.c', os.path.join(GIT, 'builtin', 'cat-file.c'), FLAGS_GIT),
]


def h(p):
    return hashlib.sha256(open(p, 'rb').read()).hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(REPO, 'qcc_zh_v2.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(REPO, a.cc)
    if not os.path.isfile(cc):
        print('SKIP（cc 缺失：%s）' % cc)
        return 0
    td = tempfile.mkdtemp(prefix='condwidth_')
    bad = skip = 0
    for name, src, flags in CASES:
        if not os.path.isfile(src):
            print('SKIP %-26s（语料缺失）' % name)
            skip += 1
            continue
        lo, iob = os.path.join(td, 'l.o'), os.path.join(td, 'i.o')
        e = dict(os.environ)
        e[_QCGEN] = 'legacy'
        r1 = subprocess.run([cc, src, '-c', '-o', lo] + flags, capture_output=True, env=e)
        e[_QCGEN] = 'ir'
        r2 = subprocess.run([cc, src, '-c', '-o', iob] + flags, capture_output=True, env=e)
        if r1.returncode or r2.returncode:
            print('FAIL %-26s COMPILE lg=%d ir=%d' % (name, r1.returncode, r2.returncode))
            bad += 1
            continue
        ok = h(lo) == h(iob)
        if not ok:
            bad += 1
        print('%-4s %-26s LG=%s IR=%s' % ('PASS' if ok else 'FAIL', name, h(lo)[:12], h(iob)[:12]))
    print('判据结果: %s（失败 %d，跳过 %d）' % ('PASS' if bad == 0 else 'FAIL', bad, skip))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
