# -*- coding: utf-8 -*-
"""刀2133 「丢弃返回值的 sret 调用」回归判据（函数级归一化指令对拍）。

病灶：`merged_iter_pqueue_remove(&mi->pq);`（reftable/merged.c 语句级丢弃，返回 16B+ 结构体）。
legacy 为它分配栈临时并 `lea rcx,[rbp-临时]`（L37075–37080「结构返丢弃」分支）；
IR 的抽调重放没有这条临时分配 ⟹ `rcx` 被当成第一实参（rdx 缺失形）⟹ 真错码。

修法（刀2133）：把 `结构返丢弃` 纳入 IR 的「调用整段捕获」（与刀91 同机制），
回放期原样重发 legacy 真实发射的整段字节。

判据（不做整 .o，因为同文件还有另一族 DIFF）：
  · `git/reftable/merged.c` 函数 `merged_iter_next_entry`：legacy/IR **归一化指令序列**完全相同
    （call/jmp 目标与 rip 偏移属于布局量，按语义屏蔽）；
  · 守卫：`git/refs.c`、`git/list-objects.c` 整 `.o` 逐字节相同（调用捕获零回归）。

用法：python scripts/check_ir_discarded_sret_call.py [--cc qcc_zh_v2.exe]
"""
from qcc_codegen import ENV_VAR as _QCGEN
import argparse
import hashlib
import os
import re
import subprocess
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GIT = os.environ.get('GIT_SRC') or r'C:\Users\Administrator\Desktop\git-2.45.2'
FLAGS_GIT = ['-I', os.path.join(REPO, 'compat_prelude.h'), '-I', os.path.join(GIT, 'compat', 'regex'),
             '-I', GIT, '-D', '__STDC_VERSION__=199901L', '-D', '__GNUC__=5',
             '-D', '_WIN32=1', '-D', 'REG_STARTEND=1']
sys.path.insert(0, os.path.join(REPO, 'scripts'))
import check_ir_strict_parity as G  # noqa: E402
from capstone import Cs, CS_ARCH_X86, CS_MODE_64  # noqa: E402

md = Cs(CS_ARCH_X86, CS_MODE_64)
HEX = re.compile(r'0x[0-9a-fA-F]+')


def func_bytes(obj, name):
    secs, names, vals, bb = G.coff(obj)
    t = next(s for s in secs if s['name'] == '.text')
    code = bb[t['praw']:t['praw'] + t['raw']]
    fns = sorted((v[0], names[i]) for i, v in enumerate(vals) if v[1] == 1 and (v[2] & 0x20) and names[i])
    for idx, (va, nm) in enumerate(fns):
        if nm == name:
            end = fns[idx + 1][0] if idx + 1 < len(fns) else len(code)
            return code[va:end]
    return None


def norm(ins):
    mn, op = ins.mnemonic, ins.op_str
    if mn.startswith('j') or mn == 'call':
        op = HEX.sub('T', op)
    if 'rip' in op:
        op = re.sub(r'rip [+-] 0x[0-9a-fA-F]+', 'rip R', op)
    return mn + ' ' + op


def build(cc, src, out, ir):
    e = dict(os.environ)
    if ir:
        e[_QCGEN] = 'ir'
    else:
        e[_QCGEN] = 'legacy'
    return subprocess.run([cc, src, '-c', '-o', out] + FLAGS_GIT, capture_output=True, env=e).returncode


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(REPO, 'qcc_zh_v2.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(REPO, a.cc)
    if not os.path.isfile(cc):
        print('SKIP（cc 缺失: %s）' % cc)
        return 0
    td = tempfile.mkdtemp(prefix='dsret_')
    bad = skip = 0

    src = os.path.join(GIT, 'reftable', 'merged.c')
    if not os.path.isfile(src):
        print('SKIP merged.c（语料缺失）')
        skip += 1
    else:
        lo, iob = os.path.join(td, 'l.o'), os.path.join(td, 'i.o')
        r1, r2 = build(cc, src, lo, False), build(cc, src, iob, True)
        if r1 or r2:
            print('FAIL merged.c COMPILE lg=%d ir=%d' % (r1, r2))
            bad += 1
        else:
            fn = 'merged_iter_next_entry'
            ba, bbb = func_bytes(lo, fn), func_bytes(iob, fn)
            if ba is None or bbb is None:
                print('FAIL merged.c 函数缺失 %s' % fn)
                bad += 1
            else:
                sa = [norm(i) for i in md.disasm(ba, 0)]
                sb = [norm(i) for i in md.disasm(bbb, 0)]
                ok = sa == sb
                if not ok:
                    bad += 1
                    for k in range(min(len(sa), len(sb))):
                        if sa[k] != sb[k]:
                            print('  首差 #%d LG:%s | IR:%s' % (k, sa[k], sb[k]))
                            break
                print('%-4s merged.c %s 指令=%d/%d' % ('PASS' if ok else 'FAIL', fn, len(sa), len(sb)))

    for rel in ('refs.c', 'list-objects.c'):
        src = os.path.join(GIT, rel)
        if not os.path.isfile(src):
            print('SKIP %-28s（语料缺失）' % rel)
            skip += 1
            continue
        lo, iob = os.path.join(td, 'l.o'), os.path.join(td, 'i.o')
        r1, r2 = build(cc, src, lo, False), build(cc, src, iob, True)
        if r1 or r2:
            print('FAIL %-28s COMPILE lg=%d ir=%d' % (rel, r1, r2))
            bad += 1
            continue
        ok = hashlib.sha256(open(lo, 'rb').read()).digest() == hashlib.sha256(open(iob, 'rb').read()).digest()
        if not ok:
            bad += 1
        print('%-4s %-28s 整 .o' % ('PASS' if ok else 'FAIL', rel))

    print('判据结果: %s（失败 %d，跳过 %d）' % ('PASS' if bad == 0 else 'FAIL', bad, skip))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
