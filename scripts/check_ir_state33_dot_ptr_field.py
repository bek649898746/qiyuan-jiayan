# -*- coding: utf-8 -*-
"""刀2125 态33 点号「指针字段」作下标基回归判据。

病灶：`mod.del[mod.del_len++] = ...`（reftable/refname.c，`mod` 是结构体**值**，
`del` 是**指针字段**）由 `存属` 态33 重放。
登记处原把「点号成员基」一律当内联数组（浮性=0 ⟹ `取帧址`），
而 legacy 对指针字段发 `mov rax,[rbp+基偏+域偏]`（载指针值）。
⟹ IR 把**字段地址**当数组基（写入字段槽内部，语义错），且字节不同。

修法：登记时若 `字段是否指 && !末凶一`（指针字段、非数组字段），
记 `浮性 = 2`（`中取帧64(基偏)`，域偏已折入基偏 ⟹ 单条 mov，与 legacy 同形）。

判据：下列文件 legacy 与 IR 两后端 `.o` SHA256 相同 ——
  · `_t/st33dot2.c`（最小复现：声明初值 + `mod.del[mod.del_len++]`）
  · `git/reftable/refname.c`（病灶）
  · `git/reftable/refname_test.c`、`git/reftable/record.c`、`git/reftable/stack.c`（守卫）

用法：python scripts/check_ir_state33_dot_ptr_field.py [--cc qcc_zh_v2.exe]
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
    ('_t/st33dot2.c', os.path.join(REPO, '_t', 'st33dot2.c'), []),
    ('git/reftable/refname.c', os.path.join(GIT, 'reftable', 'refname.c'), FLAGS_GIT),
    ('git/reftable/refname_test.c', os.path.join(GIT, 'reftable', 'refname_test.c'), FLAGS_GIT),
    ('git/reftable/record.c', os.path.join(GIT, 'reftable', 'record.c'), FLAGS_GIT),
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
    td = tempfile.mkdtemp(prefix='st33dot_')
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
