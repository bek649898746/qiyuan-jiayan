# -*- coding: utf-8 -*-
"""刀2123 逗号 RHS 解引用写（`*p = (A, B)`）编组次序回归判据。

病灶：`*errs = error("%s", buf)` 里的 `error()` 宏展开为
`(error(...), const_error())`（git-compat-util.h）。legacy 的 节点_赋值
（L40143-40145）对逗号 RHS 的顺序是：
  **`A`（左操作数，结果丢弃；纯表达式跳过）→ 目标地址/push → `B`（右操作数）**。
IR 的 `抽存` 态8（解引用写）原一律「地址/push → 源」⟹ `A` 被排到地址之后。
rm.c 的 `print_error_files` 实测整 .o 等长、指令序不同（0 字节差但 hash 不同）。

修法：态8 检测「源是逗号」（`节点_二元 && 节值表==逗号`）时只拆一层：
  左子树整体先发（纯表达式跳过）→ 目标地址/push → 右子树；其余形态逐字不变。

判据：下列文件 legacy 与 IR 两后端 `.o` SHA256 相同 ——
  · `_t/rm4.c`（最小复现：4 参 + if 体 + error 宏）
  · `git/builtin/rm.c`（病灶：print_error_files）
  · `_t/rm3.c`（近邻守卫：同宏、单函数）
  · `git/git.c`、`git/environment.c`、`git/builtin/cat-file.c`（error() 宏常见点的回归守卫）

用法：python scripts/check_ir_comma_store_order.py [--cc qcc_zh_v2.exe]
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
    ('_t/rm4.c', os.path.join(REPO, '_t', 'rm4.c'), []),
    ('git/builtin/rm.c', os.path.join(GIT, 'builtin', 'rm.c'), FLAGS_GIT),
    ('_t/rm3.c', os.path.join(REPO, '_t', 'rm3.c'), []),
    ('git/git.c', os.path.join(GIT, 'git.c'), FLAGS_GIT),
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
        print('SKIP（cc 缺失: %s）' % cc)
        return 0
    td = tempfile.mkdtemp(prefix='commastore_')
    bad = skip = 0
    for name, src, flags in CASES:
        if not os.path.isfile(src):
            print('SKIP %-28s（语料缺失）' % name)
            skip += 1
            continue
        lo, iob = os.path.join(td, 'l.o'), os.path.join(td, 'i.o')
        e = dict(os.environ)
        e[_QCGEN] = 'legacy'
        r1 = subprocess.run([cc, src, '-c', '-o', lo] + flags, capture_output=True, env=e)
        e[_QCGEN] = 'ir'
        r2 = subprocess.run([cc, src, '-c', '-o', iob] + flags, capture_output=True, env=e)
        if r1.returncode or r2.returncode:
            print('FAIL %-28s COMPILE lg=%d ir=%d' % (name, r1.returncode, r2.returncode))
            bad += 1
            continue
        ok = h(lo) == h(iob)
        if not ok:
            bad += 1
        print('%-4s %-28s LG=%s IR=%s' % ('PASS' if ok else 'FAIL', name, h(lo)[:12], h(iob)[:12]))
    print('判据结果: %s（失败 %d，跳过 %d）' % ('PASS' if bad == 0 else 'FAIL', bad, skip))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
