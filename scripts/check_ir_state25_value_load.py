# -*- coding: utf-8 -*-
"""刀2132 态25（地址口径成员）值消费按宽载值 —— 回归判据。

病灶：`cmd_hist.next->prev = &cmd_hist;`（git fast-import.c `read_next_command`）。
目标基 `cmd_hist.next` 在 `内存地址` 探测后被登记成**态25**（地址口径），
重放时态22 真发射点以 `免解=0`（值口径）重放它，但态25 只发字段地址
（`lea 根 + add 8`），legacy 还要 `mov rax,[rax]` 载指针值 ⟹ IR −3B，
且真错码（`&cmd_hist` 写进字段本身，而非 `next->prev`）。

修法（刀2132）：镜像态26 的刀548 ——
  · 态25 登记补 `域宽表[数] = *中酉`（字段宽快照）；
  · 重放：`若 (免解[节]) 返;` 之后按 `域宽表` 载值（宽 > 8 / 未知仍只给地址）。

判据：下列文件 legacy 与 IR 两后端 `.o` SHA256 相同 ——
  · `git/builtin/fast-import.c`、`git/builtin/fetch.c`、`git/builtin/sparse-checkout.c`（病灶，刀2132 三收）
  · `git/run-command.c`、`git/range-diff.c`（刀2130 守卫）
  · `git/list-objects.c`、`git/refs.c`（守卫）

用法：python scripts/check_ir_state25_value_load.py [--cc qcc_zh_v2.exe]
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
    ('git/builtin/fast-import.c', os.path.join(GIT, 'builtin', 'fast-import.c'), FLAGS_GIT),
    ('git/builtin/fetch.c', os.path.join(GIT, 'builtin', 'fetch.c'), FLAGS_GIT),
    ('git/builtin/sparse-checkout.c', os.path.join(GIT, 'builtin', 'sparse-checkout.c'), FLAGS_GIT),
    ('git/run-command.c', os.path.join(GIT, 'run-command.c'), FLAGS_GIT),
    ('git/range-diff.c', os.path.join(GIT, 'range-diff.c'), FLAGS_GIT),
    ('git/list-objects.c', os.path.join(GIT, 'list-objects.c'), FLAGS_GIT),
    ('git/refs.c', os.path.join(GIT, 'refs.c'), FLAGS_GIT),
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
    td = tempfile.mkdtemp(prefix='st25_')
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
