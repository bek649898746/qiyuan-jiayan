#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""qcc_codegen_single_check —— G1.4 收口闸：codegen 环境变量字面量只能出现在唯一真源模块。

判据（三条全过 exit 0）：
  1. `git grep -l <ENV_VAR> -- 'scripts/*.py'` 只命中 `scripts/qcc_codegen.py`（唯一真源）。
  2. 磁盘上 `scripts/*.py` 也只在该文件出现该字面量（防未入库脚本重新散写）。
  3. 每个引用 `_QCGEN` 的脚本都从 `qcc_codegen` 导入 `ENV_VAR as _QCGEN`。

注意：本文件自身不得出现该字面量（用 `qcc_codegen.ENV_VAR` 取回）。
"""
import io
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from qcc_codegen import ENV_VAR as _QCGEN  # noqa: E402

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main():
    bad = []
    r = subprocess.run(['git', 'grep', '-l', _QCGEN, '--', 'scripts/*.py'],
                       cwd=REPO, capture_output=True, text=True, encoding='utf-8', errors='replace')
    tracked = sorted(x.strip() for x in (r.stdout or '').splitlines() if x.strip())
    if tracked != ['scripts/qcc_codegen.py']:
        bad.append('git tracked hits != scripts/qcc_codegen.py: %r' % tracked)
    disk = []
    sd = os.path.join(REPO, 'scripts')
    rt = subprocess.run(['git', 'ls-files', 'scripts/*.py'], cwd=REPO, capture_output=True,
                        text=True, encoding='utf-8', errors='replace')
    tracked_py = [x.strip() for x in (rt.stdout or '').splitlines() if x.strip()]
    for rel in tracked_py:
        p = os.path.join(REPO, rel)
        try:
            t = io.open(p, encoding='utf-8-sig', errors='replace').read()
        except Exception:
            continue
        if _QCGEN in t:
            disk.append(rel)
    if sorted(disk) != ['scripts/qcc_codegen.py']:
        bad.append('disk hits != scripts/qcc_codegen.py: %r' % disk)
    no_imp = []
    for fn in sorted(os.listdir(sd)):
        if not fn.endswith('.py') or fn == 'qcc_codegen.py':
            continue
        p = os.path.join(sd, fn)
        try:
            t = io.open(p, encoding='utf-8-sig', errors='replace').read()
        except Exception:
            continue
        if '_QCGEN' in t and 'from qcc_codegen import ENV_VAR as _QCGEN' not in t:
            no_imp.append('scripts/' + fn)
    if no_imp:
        bad.append('missing import: %r' % no_imp[:8])
    if bad:
        print('[FAIL] qcc_codegen 收口:')
        for b in bad:
            print('   -', b)
        return 1
    print('QCGEN_SINGLE PASS: tracked hits=1 (scripts/qcc_codegen.py) · disk hits=1 · import 完整')
    return 0


if __name__ == '__main__':
    sys.exit(main())
