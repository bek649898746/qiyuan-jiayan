# -*- coding: utf-8 -*-
"""存态32「索引是自增」的结构体元素步长回归（刀2117）。

病灶：`p[i++] = v`（p 是指针变量、元素 >8B 结构体）的 IR 侧表 `存属[].素宽` 在登记时
把 `> 8` 钳成 4 ⟹ 回放发 `shl r11d, 2`（×4），legacy 按真实 sizeof 发 `imul`（如 ×16）
⟹ 写坏相邻元素。最小复现需要**循环体**（直线代码会走重跑，不暴露）。

判据：下列文件 legacy 与 IR 的 `.o` SHA256 相同 ——
  · `_t/store32_step3.c`（while 循环内 `p[i++] = v`，struct S = 16B）
  · `git/builtin/cat-file.c`（`queued_cmd[nr++] = call;`）
  · `git/reftable/stack.c`（同族）
  · `git/object-name.c`、`lua/lvm.c`（回归守卫 —— 前面刀的闭环文件）

用法：python scripts/check_ir_store32_struct_step.py [--cc qcc_zh_v2.exe]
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
CORPUS = r'D:\qiyuan_home\corpus'
LUA = os.path.join(CORPUS, 'lua-5.4.7')
FLAGS_GIT = ['-I', os.path.join(REPO, 'compat_prelude.h'), '-I', os.path.join(GIT, 'compat', 'regex'),
             '-I', GIT, '-D', '__STDC_VERSION__=199901L', '-D', '__GNUC__=5',
             '-D', '_WIN32=1', '-D', 'REG_STARTEND=1']
FLAGS_LUA = ['-I', LUA]

CASES = [
    ('_t/store32_step3.c', os.path.join(REPO, '_t', 'store32_step3.c'), []),
    ('git/builtin/cat-file.c', os.path.join(GIT, 'builtin', 'cat-file.c'), FLAGS_GIT),
    ('git/reftable/stack.c', os.path.join(GIT, 'reftable', 'stack.c'), FLAGS_GIT),
    ('git/object-name.c', os.path.join(GIT, 'object-name.c'), FLAGS_GIT),
    ('lua/lvm.c', os.path.join(LUA, 'lvm.c'), FLAGS_LUA),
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
    td = tempfile.mkdtemp(prefix='store32_')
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
