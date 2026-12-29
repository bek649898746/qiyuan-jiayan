# -*- coding: utf-8 -*-
"""判据：态33（成员基 + 自增索引写）的基址形态按 `取值形用[]` 快照（刀2278）。

用法: python scripts/check_ir_sequencer.py [--cc qcc_zh_v2.exe]

病灶（2026-12-13，pin 444DBAC7）：
  - git sequencer.c `ctx.items[ctx.items_nr++] = …`（首差 0x52b7d）
  - git builtin/submodule--helper.c `active_modules.entries[active_modules.nr++] = ce`
    （首差 0x19bf5）
  legacy：`lea 字段地址; mov rax,[rax]`（`码生成免解引用` 成员路径，L41704，
  同时落 `取值形用[成员] = 2`）；IR 态33 只看 `存属[].浮性==2` 发单条 `中取帧64` ⟹ 少一条 lea。
  修：态33 回放读 `取值形用[子0[目]]`：2 ⟹ 地址支（取帧址 + 缓劣）；3 ⟹ 只 lea；其余保持原判。

本判据要求 sequencer.c 与 builtin/submodule--helper.c 两模式整 .o 一致。
"""
from qcc_codegen import ENV_VAR as _QCGEN
import argparse
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GIT = r'C:\Users\Administrator\Desktop\git-2.45.2'
SRCS = [
    ('sequencer.c', os.path.join(GIT, 'sequencer.c')),
    ('submodule--helper.c', os.path.join(GIT, 'builtin', 'submodule--helper.c')),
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
    out = os.path.join(ROOT, '_t', '_crit_sequencer')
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
