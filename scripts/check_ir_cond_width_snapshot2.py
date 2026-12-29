# -*- coding: utf-8 -*-
"""刀2129 条件宽度快照回归判据（`条记[]` 快照优先）。

病灶：`while (process_queue)`（git/walker.c `loop`，`process_queue` 是文件级指针全局）。
IR 的静默首遍走 legacy 发射分支，按 `表达式是否长(子0)` 落 `条长[]`（此时判 32 位，
与 legacy 真实发射一致）；回放期原判据却**先看**实时 `表达式是否长`，而此时词法上下文
已推进到后段，同一节点被判成 64 位 ⟹ 发 `test rax`（48 85 C0），legacy 是 `test eax`
（40 85 C0）—— 等长、语义同、字节不同。

修法：新增 `条记[]` 记录 `条长[]` 是否已在首遍登记；回放统一走 `条件宽快照(节, 条节)`：
  · 有 `条记` ⟹ 只信快照（含 0）；
  · 无 `条记`（IR 接管、首遍没跑）⟹ 回退实时 `表达式是否长`（保留刀732 / 2120 的收益）。

判据：下列文件 legacy 与 IR 两后端 `.o` SHA256 相同 ——
  · `_t/condw2.c`（最小复现：静态指针全局 + `while (q)` 队列循环）
  · `git/walker.c`、`git/builtin/http-push.c`（病灶，两种条件回放形态）
  · `git/list-objects.c`、`git/refs.c`、`git/object.c`、`git/commit-reach.c`（守卫）
  · `lua/lvm.c`、`lua/lgc.c`（守卫：IR 接管、首遍未跑 ⟹ 实时判据回退路径的既有收益）

用法：python scripts/check_ir_cond_width_snapshot2.py [--cc qcc_zh_v2.exe]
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
LUA = os.environ.get('LUA_SRC') or r'D:\qiyuan_home\corpus\lua-5.4.7'
FLAGS_GIT = ['-I', os.path.join(REPO, 'compat_prelude.h'), '-I', os.path.join(GIT, 'compat', 'regex'),
             '-I', GIT, '-D', '__STDC_VERSION__=199901L', '-D', '__GNUC__=5',
             '-D', '_WIN32=1', '-D', 'REG_STARTEND=1']
FLAGS_LUA = ['-I', LUA]

CASES = [
    ('_t/condw2.c', os.path.join(REPO, '_t', 'condw2.c'), []),
    ('git/walker.c', os.path.join(GIT, 'walker.c'), FLAGS_GIT),
    ('git/http-push.c', os.path.join(GIT, 'http-push.c'), FLAGS_GIT),
    ('git/list-objects.c', os.path.join(GIT, 'list-objects.c'), FLAGS_GIT),
    ('git/refs.c', os.path.join(GIT, 'refs.c'), FLAGS_GIT),
    ('git/object.c', os.path.join(GIT, 'object.c'), FLAGS_GIT),
    ('git/commit-reach.c', os.path.join(GIT, 'commit-reach.c'), FLAGS_GIT),
    ('lua/lvm.c', os.path.join(LUA, 'lvm.c'), FLAGS_LUA),
    ('lua/lgc.c', os.path.join(LUA, 'lgc.c'), FLAGS_LUA),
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
    td = tempfile.mkdtemp(prefix='condw2_')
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
