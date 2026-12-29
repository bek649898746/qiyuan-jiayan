# -*- coding: utf-8 -*-
"""刀2130 成员写「表达式基」取址标志泄漏回归判据。

病灶（legacy 真错码）：成员写 / 数组字段写的「表达式基」路径用

    码生成免解引用 = 1; 码生成(基节点); 码生成免解引用 = 0;

求基指针。但基是 **右值**（调用返回指针 / 三元 / 指针算术）时，这个「取址模式」标志
会原样漏进它的子表达式：

    string_list_append(&env, *p)->util = (void *) *p;

`push` 的实参 `*p` 在标志下只发地址（`mov rax,[p]`），少载一层 ⟹ 被调函数收到的是
`p`（`char **`）而不是 `*p`（`char *`）。运行实证 `_t/derefrun4.c`：
legacy 旧产物打印 `[push:<垃圾>]`，IR 打印 `[push:hello]`。

修法（刀2130）：只对 **解引用基**（历史口径 `*pp` + 显式 `缓劣`）保留旧两行；
其余表达式基改走 `码生成值(基)` —— 它正是「右值求值、屏蔽外层取址模式」的唯一出口
（D6 刀5 口径）。两处：结构体整块拷贝路径与标量路径。

判据：
  · `_t/derefrun4.c` —— 两后端各编可执行文件并**真跑**，要求 rc=0（打印 `[push:hello]`）；
  · `_t/envprep.c`、`_t/crop/only_append.c` —— 最小复现，逐字节 SAME；
  · `git/run-command.c`（`prep_childenv` 病灶）、`git/range-diff.c`（同族）—— SAME；
  · `git/list-objects.c`、`git/refs.c` —— 守卫（不回归）。

用法：python scripts/check_ir_expr_base_member_write.py [--cc qcc_zh_v2.exe]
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

OBJ_CASES = [
    ('_t/envprep.c', os.path.join(REPO, '_t', 'envprep.c'), []),
    ('_t/crop/only_append.c', os.path.join(REPO, '_t', 'crop', 'only_append.c'), []),
    ('git/run-command.c', os.path.join(GIT, 'run-command.c'), FLAGS_GIT),
    ('git/range-diff.c', os.path.join(GIT, 'range-diff.c'), FLAGS_GIT),
    ('git/list-objects.c', os.path.join(GIT, 'list-objects.c'), FLAGS_GIT),
    ('git/refs.c', os.path.join(GIT, 'refs.c'), FLAGS_GIT),
]

RUN_CASE = os.path.join(REPO, '_t', 'derefrun4.c')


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
    td = tempfile.mkdtemp(prefix='exprbase_')
    bad = skip = 0

    # ① 运行实证
    if not os.path.isfile(RUN_CASE):
        print('SKIP %-28s（语料缺失）' % '_t/derefrun4.c')
        skip += 1
    else:
        for tag, codegen in (('lg', None), ('ir', 'ir')):
            exe = os.path.join(td, 'run_' + tag + '.exe')
            e = dict(os.environ)
            e[_QCGEN] = 'legacy'
            if codegen:
                e[_QCGEN] = codegen
            r = subprocess.run([cc, RUN_CASE, '-o', exe], capture_output=True, env=e)
            if r.returncode:
                print('FAIL %-28s COMPILE %s=%d' % ('_t/derefrun4.c', tag, r.returncode))
                bad += 1
                continue
            rr = subprocess.run([exe], capture_output=True)
            ok = rr.returncode == 0
            if not ok:
                bad += 1
            print('%-4s %-28s RUN %s rc=%d' % ('PASS' if ok else 'FAIL', '_t/derefrun4.c', tag, rr.returncode))

    # ② 逐字节对拍
    for name, src, flags in OBJ_CASES:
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
