# -*- coding: utf-8 -*-
"""重跑期 `参压深` 冻结回归（刀2116）。

病灶：IR 回放期为「不支持的调用形态」重跑 legacy 发射时，`参压深`（外层已压实参字节）
是回放期的值（通常 0），而首遍生成时它含外层已压字节 ⟹ 16B 对齐奇偶翻转
（`素利 = 8 * (((总计数 + 参压深) / 8 + …) & 1)`）⟹ `sub rsp,0x20` 变 `0x28`。
典型形态：**嵌套 sret 调用作外层第 4 个实参**（`outer(a,b,c, dm_from(3))`）。

判据：下列文件 legacy 与 IR 的 `.o` SHA256 相同 ——
  · `_t/rerun_align.c`（最小复现：嵌套 sret 调用作第 4 实参）
  · `git/object-name.c`（`show_date(..., DATE_MODE(SHORT))` 嵌在 `strbuf_addf` 第 4 实参）
  · `git/builtin/show-branch.c`（同族）
  · `git/pretty.c`（同族）

用法：python scripts/check_ir_rerun_align.py [--cc qcc_zh_v2.exe]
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
    ('_t/rerun_align.c', os.path.join(REPO, '_t', 'rerun_align.c'), []),
    ('git/object-name.c', os.path.join(GIT, 'object-name.c'), FLAGS_GIT),
    ('git/builtin/show-branch.c', os.path.join(GIT, 'builtin', 'show-branch.c'), FLAGS_GIT),
    ('git/pretty.c', os.path.join(GIT, 'pretty.c'), FLAGS_GIT),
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
    td = tempfile.mkdtemp(prefix='rerunalign_')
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
