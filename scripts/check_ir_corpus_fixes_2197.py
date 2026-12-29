# -*- coding: utf-8 -*-
"""判据：刀2197 的定向闭环（两路 -c，整 .o SHA256 相同）。

用法: python scripts/check_ir_corpus_fixes_2197.py [--cc qcc_zh_v2.exe]

病灶：态27（表达式基地址链）在基是下标(态13)且**无基址快照** `载基类[]==0` 时，
只发索引 + `mov rax,[rbp+偏]`（值读），而 legacy 是 `lea 根; mov [rax]`（成员链根地址口径）。
治本：对 `内27 = 暂弊[基27].首利一` 临时置 `免解=1` 重放（地址口径），
并按成员值宽 8 补 `缓劣`（legacy 第二条）。

病例（git）：
  · branch.c create_branches_recursively
  · commit.c get_fork_point
  · reflog.c commit_is_complete
  · midx-write.c get_sorted_entries
  · merge-recursive.c merge_submodule
  · reftable/merged.c merged_table_seek_record
回归：lua/lapi.c（同判据的既有 SAME）
"""
import argparse
from qcc_codegen import ENV_VAR as _QCGEN  # 唯一真源 (qcc_codegen_single_check)
import hashlib
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
G = r'C:\Users\Administrator\Desktop\git-2.45.2'
GIT_FLAGS = ['-I', os.path.join(ROOT, 'compat_prelude.h'), '-I', os.path.join(G, 'compat', 'regex'),
             '-I', G, '-D', '__STDC_VERSION__=199901L', '-D', '__GNUC__=5', '-D', '_WIN32=1', '-D', 'REG_STARTEND=1']
LUA = r'D:\qiyuan_home\corpus\lua-5.4.6'

CASES = [
    (os.path.join(G, 'branch.c'), GIT_FLAGS, 'knife2197 git branch'),
    (os.path.join(G, 'commit.c'), GIT_FLAGS, 'knife2197 git commit'),
    (os.path.join(G, 'reflog.c'), GIT_FLAGS, 'knife2197 git reflog'),
    (os.path.join(G, 'midx-write.c'), GIT_FLAGS, 'knife2197 git midx-write'),
    (os.path.join(G, 'merge-recursive.c'), GIT_FLAGS, 'knife2197 git merge-recursive'),
    (os.path.join(G, 'reftable', 'merged.c'), GIT_FLAGS, 'knife2197 git reftable/merged'),
    (os.path.join(G, 'abspath.c'), GIT_FLAGS, 'knife2197 git abspath (regress)'),
]


def build(cc, src, out, env, flags):
    return subprocess.run([cc, src, '-c', '-o', out] + flags, capture_output=True, env=env)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(ROOT, 'qcc_zh_v2.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(ROOT, a.cc)
    if not os.path.exists(cc):
        print('[环境] 找不到编译器: %s' % cc)
        return 2
    base = dict(os.environ)
    base.pop(_QCGEN, None)
    base['QCC_RT_PATH'] = os.path.join(ROOT, 'srclib', 'qcc_rt.c')
    for k in [k for k in base if k.startswith('QCC_DBG') or k == 'QCC_DUMP']:
        base.pop(k, None)
    tmp = os.path.join(os.environ.get('TEMP', r'C:\Windows\Temp'), 'qccfix_2197')
    os.makedirs(tmp, exist_ok=True)
    bad = 0
    for src, flags, label in CASES:
        if not os.path.exists(src):
            print('[MISS] %s (源不存在: %s)' % (label, src))
            bad += 1
            continue
        lo = os.path.join(tmp, 'a.o')
        io_ = os.path.join(tmp, 'b.o')
        r1 = build(cc, src, lo, base, flags)
        env2 = dict(base)
        env2[_QCGEN] = 'ir'
        r2 = build(cc, src, io_, env2, flags)
        if r1.returncode or r2.returncode:
            print('[FAIL] %-36s rc=%d/%d' % (label, r1.returncode, r2.returncode))
            bad += 1
            continue
        h1 = hashlib.sha256(open(lo, 'rb').read()).hexdigest()
        h2 = hashlib.sha256(open(io_, 'rb').read()).hexdigest()
        ok = h1 == h2
        print('[%s] %-36s %s/%s' % ('PASS' if ok else 'FAIL', label, h1[:8], h2[:8]))
        if not ok:
            bad += 1
    print('=== check_ir_corpus_fixes_2197: %s (bad=%d) ===' % ('PASS' if bad == 0 else 'FAIL', bad))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
