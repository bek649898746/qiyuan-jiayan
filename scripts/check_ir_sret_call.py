# -*- coding: utf-8 -*-
"""调用侧 sret（隐藏指针实参）回归（刀2115）。

判据：下列文件 legacy 与 IR 的 `.o` SHA256 相同 ——
  · `_t/sret2.c`（块内 / switch 内 `struct S s = make_s(x);` —— 原 IR 把普通实参放 rcx、
    call 后存回；被调方写坏栈）
  · `_t/sret1.c`（函数级同形，防回归）
  · `git/builtin/rebase.c`（`struct replay_opts replay_opts = get_replay_opts(opts);`）
  · `lua/lvm.c`、`pg` 的 sret 密集文件（回归守卫）

用法：python scripts/check_ir_sret_call.py [--cc qcc_zh_v2.exe]
"""
from qcc_codegen import ENV_VAR as _QCGEN
import argparse
import hashlib
import os
import subprocess
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CORPUS = r'D:\qiyuan_home\corpus'
GIT = os.environ.get('GIT_SRC') or r'C:\Users\Administrator\Desktop\git-2.45.2'
LUA = os.path.join(CORPUS, 'lua-5.4.7')

FLAGS_GIT = ['-I', os.path.join(REPO, 'compat_prelude.h'), '-I', os.path.join(GIT, 'compat', 'regex'),
             '-I', GIT, '-D', '__STDC_VERSION__=199901L', '-D', '__GNUC__=5',
             '-D', '_WIN32=1', '-D', 'REG_STARTEND=1']
FLAGS_LUA = ['-I', LUA]

CASES = [
    ('_t/sret2.c', os.path.join(REPO, '_t', 'sret2.c'), []),
    ('_t/sret1.c', os.path.join(REPO, '_t', 'sret1.c'), []),
    ('git/builtin/rebase.c', os.path.join(GIT, 'builtin', 'rebase.c'), FLAGS_GIT),
    ('lua/lvm.c', os.path.join(LUA, 'lvm.c'), FLAGS_LUA),
    ('lua/lobject.c', os.path.join(LUA, 'lobject.c'), FLAGS_LUA),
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
    td = tempfile.mkdtemp(prefix='sretcall_')
    bad = skip = 0
    for name, src, flags in CASES:
        if not os.path.isfile(src):
            print('SKIP %-24s（语料缺失）' % name)
            skip += 1
            continue
        lo, iob = os.path.join(td, 'l.o'), os.path.join(td, 'i.o')
        e = dict(os.environ)
        e[_QCGEN] = 'legacy'
        r1 = subprocess.run([cc, src, '-c', '-o', lo] + flags, capture_output=True, env=e)
        e[_QCGEN] = 'ir'
        r2 = subprocess.run([cc, src, '-c', '-o', iob] + flags, capture_output=True, env=e)
        if r1.returncode or r2.returncode:
            print('FAIL %-24s COMPILE lg=%d ir=%d' % (name, r1.returncode, r2.returncode))
            bad += 1
            continue
        ok = h(lo) == h(iob)
        if not ok:
            bad += 1
        print('%-4s %-24s LG=%s IR=%s' % ('PASS' if ok else 'FAIL', name, h(lo)[:12], h(iob)[:12]))
    print('判据结果: %s（失败 %d，跳过 %d）' % ('PASS' if bad == 0 else 'FAIL', bad, skip))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
