# -*- coding: utf-8 -*-
"""结构体标签 逗号续声明符 多星的 `指深` 回归（刀2118）。

病灶：`struct S **a, **b;`（局部）的**续声明符**路径把 `现环=2` 只记了 `数组元素尺寸=8`，
**漏记 `指深`**（留 0）；单星走 `指深=1` 分支。⟹ `表达式指深(*b)=0` ⟹ 态14 把
`免解[解引用]=1` ⟹ 回放只发地址、少一次 `b` 取值载入 ⟹ `(*b)->x` 少一条 `mov rax,[rax]`
（legacy 2 条、IR 1 条，−3 字节；真错码）。

判据：下列文件 legacy 与 IR 的 `.o` SHA256 相同 ——
  · `_t/pdsh8.c`（`struct S **a, **b; a=p; b=p; return (*b)->x;`）
  · `_t/pdsh3.c`（同形，历史最小复现）
  · `git/environment.c`（`expand_namespace` 的 `(*c)->buf`）
  · `git/builtin/clean.c`、`git/builtin/reflog.c`、`git/trailer.c`（同族）
  · `git/object-name.c`、`git/builtin/cat-file.c`（回归守卫）

用法：python scripts/check_ir_commadecl_ptr_depth.py [--cc qcc_zh_v2.exe]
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
    ('_t/pdsh8.c', os.path.join(REPO, '_t', 'pdsh8.c'), []),
    ('_t/pdsh3.c', os.path.join(REPO, '_t', 'pdsh3.c'), []),
    ('git/environment.c', os.path.join(GIT, 'environment.c'), FLAGS_GIT),
    ('git/builtin/clean.c', os.path.join(GIT, 'builtin', 'clean.c'), FLAGS_GIT),
    ('git/builtin/reflog.c', os.path.join(GIT, 'builtin', 'reflog.c'), FLAGS_GIT),
    ('git/trailer.c', os.path.join(GIT, 'trailer.c'), FLAGS_GIT),
    ('git/object-name.c', os.path.join(GIT, 'object-name.c'), FLAGS_GIT),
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
    td = tempfile.mkdtemp(prefix='commadecl_')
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
