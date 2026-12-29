# -*- coding: utf-8 -*-
"""刀2124 结构体返回（sret）各支的 IR `jmp 尾声` 回归判据。

病灶：legacy `例 节点_返节` 的 `当前函数结构返` 分支有三个子支（变量 / 调用·三目 / 数组元素·成员链），
IR `抽返` 对结构体返回走「整段重跑」，但刀1866 只给**变量支**补了
`若 (IR后端查() != 0 && 静默发 == 0) 相对跳转(...)`；另两支持续缺 `jmp 尾声`
（普通 legacy 由尾部 L38207 的 `IR后端查() == 0` 门发射 ⟹ IR 模式被抑制）。
实测 `return pq.heap[0];`（reftable/pq.c `merged_iter_pqueue_top`）IR 少 1 条 jmp（−5B）。

修法：给「调用/三目」支与「数组元素/成员链」支补同一门（与变量支逐字同形）。

判据：下列文件 legacy 与 IR 两后端 `.o` SHA256 相同 ——
  · `_t/sret_ret2.c`（最小复现：大结构体 + `return arr[i];` ×2）
  · `git/reftable/pq.c`、`git/reftable/pq_test.c`（病灶与同族）
  · `git/reftable/record.c`、`git/reftable/stack.c`、`git/reftable/writer.c`（回归守卫）

用法：python scripts/check_ir_sret_return_jmp.py [--cc qcc_zh_v2.exe]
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
    ('_t/sret_ret2.c', os.path.join(REPO, '_t', 'sret_ret2.c'), []),
    ('git/reftable/pq.c', os.path.join(GIT, 'reftable', 'pq.c'), FLAGS_GIT),
    ('git/reftable/pq_test.c', os.path.join(GIT, 'reftable', 'pq_test.c'), FLAGS_GIT),
    ('git/reftable/record.c', os.path.join(GIT, 'reftable', 'record.c'), FLAGS_GIT),
    ('git/reftable/stack.c', os.path.join(GIT, 'reftable', 'stack.c'), FLAGS_GIT),
    ('git/reftable/writer.c', os.path.join(GIT, 'reftable', 'writer.c'), FLAGS_GIT),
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
    td = tempfile.mkdtemp(prefix='sretret_')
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
