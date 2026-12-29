# -*- coding: utf-8 -*-
"""判据：刀2255a —— 地址口径成员读的形态快照（态3 = lea + 载，branch.c）。

用法: python scripts/check_ir_member_addr_shape.py [--cc qcc_zh_v2.exe]

病灶（git branch.c `create_branches_recursively`，首差 0x14219）：
  `submodule_entry_list.entries[i]` —— 成员 `entries` 是指针字段（域偏 0），
  legacy 在 `码生成免解引用`（作下标基）下先发 `副失`(lea 槽) 再发 `缓劣`(载指针值)，
  IR 态3 回放一律 `中取帧64`（直接 mov）⟹ 少一条 lea、整体偏移 9 字节。
  同一节点在值读上下文（非地址口径）legacy 是 mov ⟹ 只能是**使用点快照**。

修法：
  · legacy 发射侧（成员本地值分支的 `码生成免解引用` 支）按使用节点落
    `取值形用[] = 2`（lea+载） / `3`（只 lea）；
  · `抽载` 态3 回放先读该快照：2 ⟹ `取帧址 + 缓劣`、3 ⟹ `取帧址`，其余逐字不变。

通过条件：`branch.c` 的 legacy / IR .o **整文件字节相同**（旧 pin 为 DIFF，首差 0x14219）。
"""
from qcc_codegen import ENV_VAR as _QCGEN
import argparse
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GIT = r'C:\Users\Administrator\Desktop\git-2.45.2'
SRC = os.path.join(GIT, 'branch.c')
FLAGS = ['-I', r'C:\Users\Administrator\Desktop\qiyuan-jiayan\compat_prelude.h',
         '-I', os.path.join(GIT, 'compat', 'regex'),
         '-I', GIT,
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
    if not os.path.exists(SRC):
        print('[环境] 找不到语料: %s' % SRC)
        return 2
    out = os.path.join(ROOT, '_t', '_crit2255a')
    os.makedirs(out, exist_ok=True)
    base = dict(os.environ)
    base[_QCGEN] = 'legacy'
    base['QCC_RT_PATH'] = os.path.join(ROOT, 'srclib', 'qcc_rt.c')
    for k in [k for k in base if k.startswith('QCC_DBG') or k == 'QCC_DUMP']:
        base.pop(k, None)
    lo, io_ = os.path.join(out, 'a.o'), os.path.join(out, 'b.o')
    r1 = subprocess.run([cc, SRC, '-c', '-o', lo] + FLAGS, capture_output=True, env=base)
    env2 = dict(base)
    env2[_QCGEN] = 'ir'
    r2 = subprocess.run([cc, SRC, '-c', '-o', io_] + FLAGS, capture_output=True, env=env2)
    if r1.returncode or r2.returncode:
        print('[环境] 编译失败 rc=%d/%d' % (r1.returncode, r2.returncode))
        return 2
    b1, b2 = open(lo, 'rb').read(), open(io_, 'rb').read()
    if b1 != b2:
        print('[FAIL] .o 不一致: legacy %d B / IR %d B' % (len(b1), len(b2)))
        return 1
    print('[PASS] branch.o 整文件一致 (%d B)' % len(b1))
    return 0


if __name__ == '__main__':
    sys.exit(main())
