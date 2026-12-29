# -*- coding: utf-8 -*-
"""刀2121 静态基按登记快照发射（态22/态13 成员写）回归判据。

病灶：`X[i].field = v`（X 为文件级静态数组）在 IR 重放时，态22/态13 的静态基分支
原来走 `IR发节点(基节点)`。基节点在该时刻的 `算子` 可能是 0（静默期 `内存地址`
尚未给它落 L1 载体）⟹ 落「重跑 legacy 码生成」兜底；而重放期 `变量数组()` 的
文件级静态回退失效 ⟹ 静态数组被判成标量 ⟹ 发 `标零`（mov eax,[rip]），
legacy 发 `缺捌`（lea rax,[rip]）⟹ 每个站点差 1 字节。
实测 git fsck `prepare_msg_ids` 的 `msg_id_info[i].downcased = q` 两处差 2 字节。

修法：静态基改用登记期快照 `载基类/载基数/载基指/载基偏/载基符` 直接发射
（数组 → 缺捌；静态指针变量 → 满丁），不再依赖重放期可见性与基节点的 L1 载体。

判据：下列文��� legacy 与 IR 两后端 `.o` SHA256 相同 ——
  · `git/fsck.c`（病灶：prepare_msg_ids 两处 `msg_id_info[i].X = q`）
  · `_t/static_base8.c`（形态守卫：匿名结构体静态数组 + 指针成员写）
  · `git/git.c`、`git/environment.c`、`git/object-name.c`、`git/builtin/cat-file.c`、
    `git/builtin/checkout.c`、`git/reftable/stack.c`（回归守卫：同族静态基站点）

用法：python scripts/check_ir_static_base_store.py [--cc qcc_zh_v2.exe]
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
    ('git/fsck.c', os.path.join(GIT, 'fsck.c'), FLAGS_GIT),
    ('_t/static_base8.c', os.path.join(REPO, '_t', 'static_base8.c'), []),
    ('git/git.c', os.path.join(GIT, 'git.c'), FLAGS_GIT),
    ('git/environment.c', os.path.join(GIT, 'environment.c'), FLAGS_GIT),
    ('git/object-name.c', os.path.join(GIT, 'object-name.c'), FLAGS_GIT),
    ('git/builtin/cat-file.c', os.path.join(GIT, 'builtin', 'cat-file.c'), FLAGS_GIT),
    ('git/builtin/checkout.c', os.path.join(GIT, 'builtin', 'checkout.c'), FLAGS_GIT),
    ('git/reftable/stack.c', os.path.join(GIT, 'reftable', 'stack.c'), FLAGS_GIT),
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
    td = tempfile.mkdtemp(prefix='staticbase_')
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
