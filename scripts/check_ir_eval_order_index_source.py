# -*- coding: utf-8 -*-
"""判据：`arr[i++].field = src` 的索引/源求值次序（已绿；刀2282/2283 修复）。

修法：
  - legacy 嵌套基下标写 元素宽 > 8 补整块拷贝（原 4 字节存源地址）；
  - IR 态11 按 `存序` 现场复刻 legacy「源先」顺序，态33 宽 > 8 整块拷贝；
  - IR `回放增减` 遵守 R-POSTINC-MEMO（回放登记备忘，第二次使用只重载旧值）。
  ⟹ `add-interactive.c` / `combine-diff.c` 整文件一致（首差 0x1fa12 / 0x1be5b 消失）。

用法: python scripts/check_ir_eval_order_index_source.py [--cc qcc_zh_v2.exe]

病灶（2026-12-13，pin FC932DBE）：
  - git add-interactive.c `run_patch` 首差 0x1fa12
  - git combine-diff.c `give_context` 首差 0x1bad7
  legacy：先求索引 `i++`（旧值物化进 `__pinc_<节>` 栈临时）→ 压源 → 载临时 → 缩放/存；
  IR 态33：先压源 → 再求索引。
  C 语义未规定两者次序 ⟹ 需按使用节点落「次序快照」。
"""
from qcc_codegen import ENV_VAR as _QCGEN
import argparse
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GIT = r'C:\Users\Administrator\Desktop\git-2.45.2'
SRCS = [
    ('add-interactive.c', os.path.join(GIT, 'add-interactive.c')),
    ('combine-diff.c', os.path.join(GIT, 'combine-diff.c')),
]
GFLAGS = ['-I', os.path.join(ROOT, 'compat_prelude.h'),
          '-I', os.path.join(GIT, 'compat', 'regex'), '-I', GIT,
          '-D', '__STDC_VERSION__=199901L', '-D', '__GNUC__=5',
          '-D', '_WIN32=1', '-D', 'REG_STARTEND=1']


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(ROOT, 'qcc_zh_v2.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(ROOT, a.cc)
    if not os.path.exists(cc):
        print('[环境] 找不到编译器: %s' % cc)
        return 2
    out = os.path.join(ROOT, '_t', '_crit_eval_order')
    os.makedirs(out, exist_ok=True)
    base = dict(os.environ)
    base[_QCGEN] = 'legacy'
    base['QCC_RT_PATH'] = os.path.join(ROOT, 'srclib', 'qcc_rt.c')
    for k in [k for k in base if k.startswith('QCC_DBG') or k == 'QCC_DUMP']:
        base.pop(k, None)
    ir = dict(base)
    ir[_QCGEN] = 'ir'
    rc = 0
    for tag, src in SRCS:
        lo = os.path.join(out, tag + '.l.o')
        io_ = os.path.join(out, tag + '.i.o')
        r1 = subprocess.run([cc, src, '-c', '-o', lo] + GFLAGS, capture_output=True, env=base)
        r2 = subprocess.run([cc, src, '-c', '-o', io_] + GFLAGS, capture_output=True, env=ir)
        if r1.returncode or r2.returncode:
            print('[FAIL] %s 编译失败 rc=%d/%d' % (tag, r1.returncode, r2.returncode))
            rc = 1
            continue
        b1, b2 = open(lo, 'rb').read(), open(io_, 'rb').read()
        if b1 != b2:
            print('[FAIL] %s .o 不一致: legacy %d B / IR %d B' % (tag, len(b1), len(b2)))
            rc = 1
        else:
            print('[PASS] %s 整文件一致 (%d B)' % (tag, len(b1)))
    return rc


if __name__ == '__main__':
    sys.exit(main())
