# -*- coding: utf-8 -*-
"""态22 链式成员写 末级偏移回归（刀2119）。

病灶：`X->Y.Z = v`（基是成员、链级数>=2）的 `尾浅(末级域偏)` 被跳过条件
`!(链级数[目] >= 2)` 误吞 —— 而链模型只在 `存属[目].基偏 >= 0` 的分支里使用；
`基偏 < 0` 时链循环没跑 ⟹ 末级 `add rax,偏移` 丢失 ⟹ 写错址。

判据：下列文件 legacy 与 IR 的 `.o` SHA256 相同 ——
  · `_t/chain_store4.c`（`if (the_repository) { the_repository->settings.full_index = 0; }`）
  · `git/builtin/checkout.c`（`the_repository->settings.command_requires_full_index = 0;`）
  · `git/builtin/diff.c`、`builtin/log.c`、`builtin/pull.c`、`builtin/describe.c`、
    `builtin/diff-tree.c`、`builtin/grep.c`、`builtin/rev-parse.c`（同族）
  · `git/builtin/cat-file.c`、`git/environment.c`（回归守卫）

用法：python scripts/check_ir_chain_store_tail.py [--cc qcc_zh_v2.exe]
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
    ('_t/chain_store4.c', os.path.join(REPO, '_t', 'chain_store4.c'), []),
    ('git/builtin/checkout.c', os.path.join(GIT, 'builtin', 'checkout.c'), FLAGS_GIT),
    ('git/builtin/diff.c', os.path.join(GIT, 'builtin', 'diff.c'), FLAGS_GIT),
    ('git/builtin/log.c', os.path.join(GIT, 'builtin', 'log.c'), FLAGS_GIT),
    ('git/builtin/pull.c', os.path.join(GIT, 'builtin', 'pull.c'), FLAGS_GIT),
    ('git/builtin/describe.c', os.path.join(GIT, 'builtin', 'describe.c'), FLAGS_GIT),
    ('git/builtin/diff-tree.c', os.path.join(GIT, 'builtin', 'diff-tree.c'), FLAGS_GIT),
    ('git/builtin/grep.c', os.path.join(GIT, 'builtin', 'grep.c'), FLAGS_GIT),
    ('git/builtin/rev-parse.c', os.path.join(GIT, 'builtin', 'rev-parse.c'), FLAGS_GIT),
    ('git/builtin/cat-file.c', os.path.join(GIT, 'builtin', 'cat-file.c'), FLAGS_GIT),
    ('git/environment.c', os.path.join(GIT, 'environment.c'), FLAGS_GIT),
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
    td = tempfile.mkdtemp(prefix='chaintail_')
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
