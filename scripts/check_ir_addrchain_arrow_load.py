# -*- coding: utf-8 -*-
"""判据（红转绿）：刀2268 待修 —— 地址链内箭头载值缺失（remote.c / unpack-trees.c）。

用法: python scripts/check_ir_addrchain_arrow_load.py [--cc qcc_zh_v2.exe]

病灶：
  git remote.c `alias_all_urls`（首差 0x1ce8c）/ unpack-trees.c `unpack_sparse_callback`（首差 0x22365）
  `remote_state->remotes[i]->pushurl[j] = …` 的**写目标地址链**里，`remotes[i]` 是
  「8 字节指针元素」，`->` 需要把元素值载入（legacy `mov rax,[rax]`）。
  IR 回放：该下标节点 态13 / 免解=1 / 素G=8 / 表达式指深=2 / 父算子=1051，
  本应过 L13376 的两道门；但整条链是**态11 存目标地址**（`抑下载=1`，L15239）
  ⟹ 态13 早退；补载靠 `存载[目]`快照（L15254），而该快照只由 `例 节点_下标`
  的 legacy 路径登记（L40368）⟹ 箭头分支（`内存地址` 的 `计排 && !基址即值`）
  发出的这条载没有被快照捕获 ⟹ IR 少一条 `mov rax,[rax]`（等长 −3/+? 字节）。

通过条件（红转绿）：下列两个 .o 两模式整文件字节相同。
  当前（旧）状态：FAIL（DIFF），与 INVESTIGATION/NOTE 记录一致。
"""
from qcc_codegen import ENV_VAR as _QCGEN
import argparse
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GIT = r'C:\Users\Administrator\Desktop\git-2.45.2'
FLAGS = ['-I', os.path.join(ROOT, 'compat_prelude.h'),
         '-I', os.path.join(GIT, 'compat', 'regex'),
         '-I', GIT,
         '-D', '__STDC_VERSION__=199901L', '-D', '__GNUC__=5',
         '-D', '_WIN32=1', '-D', 'REG_STARTEND=1']
FILES = ['remote.c', 'unpack-trees.c']


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(ROOT, 'qcc_zh_v2.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(ROOT, a.cc)
    if not os.path.exists(cc):
        print('[环境] 找不到编译器: %s' % cc)
        return 2
    out = os.path.join(ROOT, '_t', '_crit2268')
    os.makedirs(out, exist_ok=True)
    base = dict(os.environ)
    base[_QCGEN] = 'legacy'
    base['QCC_RT_PATH'] = os.path.join(ROOT, 'srclib', 'qcc_rt.c')
    for k in [k for k in base if k.startswith('QCC_DBG') or k == 'QCC_DUMP']:
        base.pop(k, None)
    rc = 0
    for rel in FILES:
        src = os.path.join(GIT, rel)
        if not os.path.exists(src):
            print('[环境] 找不到语料: %s' % src)
            return 2
        lo = os.path.join(out, 'a_' + os.path.basename(rel) + '.o')
        io_ = os.path.join(out, 'b_' + os.path.basename(rel) + '.o')
        r1 = subprocess.run([cc, src, '-c', '-o', lo] + FLAGS, capture_output=True, env=base)
        env2 = dict(base)
        env2[_QCGEN] = 'ir'
        r2 = subprocess.run([cc, src, '-c', '-o', io_] + FLAGS, capture_output=True, env=env2)
        if r1.returncode or r2.returncode:
            print('[FAIL] %s 编译失败 rc=%d/%d' % (rel, r1.returncode, r2.returncode))
            rc = 1
            continue
        b1, b2 = open(lo, 'rb').read(), open(io_, 'rb').read()
        if b1 != b2:
            print('[FAIL] %s .o 不一致: legacy %d B / IR %d B' % (rel, len(b1), len(b2)))
            rc = 1
        else:
            print('[PASS] %s 整文件一致 (%d B)' % (rel, len(b1)))
    return rc


if __name__ == '__main__':
    sys.exit(main())
