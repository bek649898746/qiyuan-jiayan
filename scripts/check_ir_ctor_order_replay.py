#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""check_ir_ctor_order_replay.py —— IR 带构序（按值结构体）形态回放接管判据（R6 CTORORDER）

背景（2026-12-23 虾米 · R6 根治）：
  `IR发节点体` 顶部原有一处顶层 T4 回退（`旧路重跑(节)`）：
    三元 带构序 / 成员·箭头 带构序 / 调用 带构序（或 调构态/调构偏 非 0）
  这些按值结构体形态实际已由 IR 侧承接（结构体值拷贝 态32/33/34、sret 构态 rcx、成员链
  态25/26/27）⟹ 顶层回退只是遗留冗余，让这些形态在 IR 模式下整节点回退 legacy。
  本判据：解除该 T4 回退后，最小载体 legacy/IR `-c` 产物逐字节相同 + IR 16 条判据 + 25 形态族。

判据（全部通过才 PASS）：
  S1 静态防回退：主源不再含该顶层 T4 条件块（三元/成员/调用 带构序 三处）
  B1..B8 最小载体 legacy vs IR `-c` 产物逐字节相同（SHA256）
  F1 `check_ir_owns_codegen.py` 16 条全绿
  F2 `check_ir_forms.py` 25/25 形态族逐字节一致

用法：python scripts\\check_ir_ctor_order_replay.py [--cc qcc_zh_v2.exe]
退出码：0 = PASS；1 = FAIL；2 = 环境未就绪
"""
from qcc_codegen import ENV_VAR as _QCGEN
import argparse
import hashlib
import os
import subprocess
import sys
import tempfile

sys.stdout.reconfigure(encoding='utf-8', errors='replace')

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAIN = os.path.join(ROOT, 'srclib_jiayan', 'qcc_zh.jy')

CASES = [
    ('c1_struct_ternary', '''struct S { int x; int y; };
int f(int c) { struct S a; struct S b; struct S r; a.x=1; a.y=2; b.x=3; b.y=4; r = c ? a : b; return r.x + r.y; }
'''),
    ('c2_member_struct', '''struct T { int v; };
struct S { struct T t; int z; };
int f(struct S s) { return s.t.v + s.z; }
'''),
    ('c3_arrow_struct', '''struct T { int v; };
struct S { struct T t; int z; };
int f(struct S *p) { return p->t.v + p->z; }
'''),
    ('c4_call_sret', '''struct S { int x; int y; };
struct S mk(int x) { struct S s; s.x=x; s.y=x+1; return s; }
int f(int a) { struct S r; r = mk(a); return r.x + r.y; }
'''),
    ('c5_call_sret_chain', '''struct S { int x; int y; };
struct S mk(int x) { struct S s; s.x=x; s.y=x+1; return s; }
int f(int a) { return mk(a).x + mk(a).y; }
'''),
    ('c6_struct_arg', '''struct S { int x; int y; };
int g(struct S s) { return s.x + s.y; }
int f(int c) { struct S a; struct S b; a.x=5; a.y=6; b.x=7; b.y=8; return g(c ? a : b); }
'''),
    ('c7_extern_sret', '''struct S { int x; int y; };
struct S g(void);
int f(int a) { struct S r; r = g(); return r.x; }
'''),
]


def sha(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def compile_one(exe, src, out, ir):
    env = dict(os.environ)
    if ir:
        env[_QCGEN] = 'ir'
    else:
        env[_QCGEN] = 'legacy'
    rt = os.path.join(ROOT, 'srclib', 'qcc_rt.c')
    if os.path.exists(rt):
        env['QCC_RT_PATH'] = rt
    p = subprocess.run([exe, src, '-c', '-o', out], capture_output=True, text=True,
                       encoding='utf-8', errors='replace', env=env)
    return p.returncode, (p.stdout or '') + (p.stderr or '')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(ROOT, 'qcc_zh_v2.exe'))
    a = ap.parse_args()
    exe = a.cc if os.path.isabs(a.cc) else os.path.join(ROOT, a.cc)
    if not os.path.exists(exe):
        print(f'[环境] 找不到编译器: {exe}')
        return 2
    if not os.path.exists(MAIN):
        print(f'[环境] 找不到主源: {MAIN}')
        return 2

    bad = 0
    print('=' * 74)
    print('  IR 带构序（按值结构体）形态回放接管判据（R6 CTORORDER）')
    print(f'  编译器: {exe}')
    print('=' * 74)

    src = open(MAIN, encoding='utf-8').read()
    for tag, pat in (('S1-三元构序', '型FB == 节点_三元 && 表达式构序(节) >= 0'),
                     ('S1-成员构序', '型FB == 节点_成员 || 型FB == 节点_箭头'),
                     ('S1-调用构序', '型FB == 节点_调用 && (表达式构序(节) >= 0 || 调构态[节] != 0')):
        ok = pat not in src
        if not ok:
            bad += 1
        print('%-4s %-14s %s' % ('PASS' if ok else 'FAIL', tag,
                                 '已解除/无旧式' if ok else ('仍存在: ' + pat)))

    tmp = tempfile.mkdtemp(prefix='irctor_', dir=os.environ.get('TEMP'))
    for name, body in CASES:
        p = os.path.join(tmp, name + '.c')
        with open(p, 'w', encoding='utf-8', newline='\n') as f:
            f.write(body)
        lo = os.path.join(tmp, name + '.lg.o')
        io_ = os.path.join(tmp, name + '.ir.o')
        r1, o1 = compile_one(exe, p, lo, False)
        r2, o2 = compile_one(exe, p, io_, True)
        if r1 != 0 or r2 != 0:
            bad += 1
            print('FAIL %-24s 编译失败 lg=%d ir=%d  %s' % (name, r1, r2, (o2 or o1)[:120]))
            continue
        h1, h2 = sha(lo), sha(io_)
        ok = h1 == h2
        if not ok:
            bad += 1
        print('%-4s %-24s LG=%s IR=%s' % ('PASS' if ok else 'FAIL', name, h1[:12], h2[:12]))

    for tag, sname, needle in (('F1_owns', 'check_ir_owns_codegen.py', 'IR 十六条判据全绿'),
                               ('F2_forms', 'check_ir_forms.py', '形态族：25/25 通过')):
        cp = os.path.join(ROOT, 'scripts', sname)
        r = subprocess.run([sys.executable, '-X', 'utf8', cp, '--cc', exe],
                           capture_output=True, text=True, encoding='utf-8', errors='replace')
        out = (r.stdout or '') + (r.stderr or '')
        ok = (r.returncode == 0 and needle in out)
        if not ok:
            bad += 1
        print('%-4s %-24s %s' % ('PASS' if ok else 'FAIL', tag,
                                 needle if ok else ('%s rc=%d' % (sname, r.returncode))))

    print()
    if bad == 0:
        print('[通过 PASS] IR 带构序形态回放接管判据全绿（S1/B1..B7/F1/F2）')
        return 0
    print(f'[FAIL] 失败 {bad} 项')
    return 1


if __name__ == '__main__':
    sys.exit(main())
