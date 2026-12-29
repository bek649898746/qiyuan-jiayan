# -*- coding: utf-8 -*-
"""刀2122 态23 变量基次序（下标基 + 结构体字段整块拷贝）回归判据。

病灶：`X[i].field = src`（field 为 >8 字节结构体，`src` 为结构体数组元素）由
`存属` 态23 重放。态23 对**变量基**（指针变量 / 局部数组）原先用
「先载基 → 后缩放（内壹一）」，而 legacy 的目标地址经
`码生成免解引用=1; 码生成(下标)` ⟹ `例 节点_下标` 的变量基分支是
「索引 → 缩放 → 载基 → movsxd → add」⟹ 每个站点差 1 条指令 / 2 字节。
实测 git tree-walk `traverse_trees` 的 `tx[i].d = t[i]`（整 .o −2）。

修法：态23 的地址发射按登记期快照分四种基形态（与 态13/态22 同源）：
  载基类==1              → 缩放 → 静态基发射（数组→缺捌 / 指针→满丁）
  载基类==2 && 基数0 指1  → 缩放 → `中取帧64(载基偏)`（指针变量）
  载基类==2 && 基数1      → 缩放 → `取帧址(载基偏)`（局部数组）
  其余（表达式/成员基）    → 保持原「载基 → 缩放」次序

判据：下列文件 legacy 与 IR 两后端 `.o` SHA256 相同 ——
  · `_t/tw2.c`（最小复现：`tx[i].d = t[i]`，元素 84/88 字节）
  · `git/tree-walk.c`（病灶：traverse_trees）
  · `_t/tw1.c`（近邻守卫：`tx[i].d = i`，标量成员写）
  · `git/fsck.c`、`git/environment.c`、`git/builtin/checkout.c`、
    `git/reftable/stack.c`（回归守卫）

用法：python scripts/check_ir_state23_var_base.py [--cc qcc_zh_v2.exe]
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
    ('_t/tw2.c', os.path.join(REPO, '_t', 'tw2.c'), []),
    ('git/tree-walk.c', os.path.join(GIT, 'tree-walk.c'), FLAGS_GIT),
    ('_t/tw1.c', os.path.join(REPO, '_t', 'tw1.c'), []),
    ('git/fsck.c', os.path.join(GIT, 'fsck.c'), FLAGS_GIT),
    ('git/environment.c', os.path.join(GIT, 'environment.c'), FLAGS_GIT),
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
    td = tempfile.mkdtemp(prefix='state23_')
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
