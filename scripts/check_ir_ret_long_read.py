#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""check_ir_ret_long_read.py —— IR `抽返` 32 位标量返回 读宽（R8 RETLONGREAD）

背景（2026-12-23 虾米 · R8 根治）：
  `抽返` 回放原有设点：
      `若 (子0[节] >= 0 && 子0[节] < 缓集 && 节长标[子0[节]] && 源 >= 值基) IR值长读 = 1;`
  （`IR值长读` 让值引用读发 `移寄存器帧64` = `mov rax,[rbp+off]`）。
  但 legacy 对 32 位标量（int 变量）返回 64 位类型（`return (size_t)nprinted;`）是
  **32 位读 + movsxd**（`mov eax,[rbp+off]` + `movslq %eax,%rax`；下方 `IR扩64` 同源补）。
  置 1 后 IR 发 `mov rax` + 仍补 `movslq`（双重），字节与 legacy 不同（语义同；pg `pvsnprintf` 1 处）。
  R5 解除 抽调/抽返 T4 回退后该差异暴露（pg 套定向：`psprintf.c` DIFF）。
  修：删除该设点（`IR值长读` 不再由 抽返 置位；下方 `IR扩64` 保留）。

判据（全部通过才 PASS）：
  S1 静态防回退：主源不再含 `节长标[子0[节]] && 源 >= 值基) IR值长读 = 1` 旧式
  B1..B5 最小载体 legacy vs IR `-c` 产物逐字节相同：
        size_t(typedef unsigned long long) 返回 cast / size_t 内建 /
        unsigned long 返回 cast / long 返回 int / int 返回 int（回归）
  R1 运行语义：`f(5,100)==5 && f(100,50)==0`，legacy/IR 两路运行 rc=0
  F1 `check_ir_owns_codegen.py` 16 条全绿 · F2 `check_ir_forms.py` 25/25 形态族逐字节一致

用法：python scripts\\check_ir_ret_long_read.py [--cc qcc_zh_v2.exe]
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
    ('B1_size_t_typedef', '''typedef unsigned long long size_t;
size_t f(int nprinted, size_t len){ if ((size_t)nprinted < len) return (size_t)nprinted; return 0; }
'''),
    ('B2_size_t_builtin', '''size_t f(int nprinted, size_t len){ if ((size_t)nprinted < len) return (size_t)nprinted; return 0; }
'''),
    ('B3_unsigned_long', '''unsigned long f(int nprinted, unsigned long len){ if ((unsigned long)nprinted < len) return (unsigned long)nprinted; return 0; }
'''),
    ('B4_long_ret_int', '''long f(int x){ return x; }
long g(int x){ if (x > 0) return (long)x; return 0; }
'''),
    ('B5_int_ret_int', '''int f(int x){ return x; }
'''),
]

RUN_SRC = r'''typedef unsigned long long size_t;
size_t f(int nprinted, size_t len){ if ((size_t)nprinted < len) return (size_t)nprinted; return 0; }
int main(void){ return (f(5, 100) == 5 && f(100, 50) == 0) ? 0 : 1; }
'''


def sha(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def run_cc(exe, args, env_extra=None):
    env = dict(os.environ)
    env[_QCGEN] = 'legacy'
    if env_extra:
        env.update(env_extra)
    rt = os.path.join(ROOT, 'srclib', 'qcc_rt.c')
    if os.path.exists(rt):
        env['QCC_RT_PATH'] = rt
    p = subprocess.run([exe] + args, capture_output=True, text=True,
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
    print('  IR 抽返 32 位标量返回 读宽判据（R8 RETLONGREAD）')
    print(f'  编译器: {exe}')
    print('=' * 74)

    src = open(MAIN, encoding='utf-8').read()
    oldpat = '节长标[子0[节]] && 源 >= 值基) IR值长读 = 1'
    ok_s = oldpat not in src and 'R8 RETLONGREAD' in src
    if not ok_s:
        bad += 1
    print('%-4s %-24s %s' % ('PASS' if ok_s else 'FAIL', 'S1_旧设点已删',
                             '抽返 IR值长读=1 设点已移除' if ok_s else ('仍存在或未标注: ' + oldpat)))

    tmp = tempfile.mkdtemp(prefix='irretlong_', dir=os.environ.get('TEMP'))
    for name, body in CASES:
        p = os.path.join(tmp, name + '.c')
        with open(p, 'w', encoding='utf-8', newline='\n') as f:
            f.write(body)
        lo = os.path.join(tmp, name + '.lg.o')
        io_ = os.path.join(tmp, name + '.ir.o')
        r1, o1 = run_cc(exe, [p, '-c', '-o', lo])
        r2, o2 = run_cc(exe, [p, '-c', '-o', io_], {_QCGEN: 'ir'})
        if r1 != 0 or r2 != 0:
            bad += 1
            print('FAIL %-24s 编译失败 lg=%d ir=%d  %s' % (name, r1, r2, (o2 or o1)[:120]))
            continue
        h1, h2 = sha(lo), sha(io_)
        ok = h1 == h2
        if not ok:
            bad += 1
        print('%-4s %-24s LG=%s IR=%s' % ('PASS' if ok else 'FAIL', name, h1[:12], h2[:12]))

    p = os.path.join(tmp, 'run_case.c')
    with open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(RUN_SRC)
    run_ok = True
    for mode, ex in (('legacy', None), ('ir', {_QCGEN: 'ir'})):
        exe_r = os.path.join(tmp, 'run_%s.exe' % mode)
        rc, txt = run_cc(exe, [p, '-o', exe_r], ex)
        if rc != 0:
            run_ok = False
            print('FAIL R1_%s 编译 rc=%d %s' % (mode, rc, txt[:120]))
            break
        rr = subprocess.run([exe_r], capture_output=True)
        if rr.returncode != 0:
            run_ok = False
            print('FAIL R1_%s 运行 rc=%d' % (mode, rr.returncode))
    if not run_ok:
        bad += 1
    else:
        print('%-4s %-24s legacy/IR 两路运行 rc=0（返回值正确）' % ('PASS', 'R1_运行语义'))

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
        print('[通过 PASS] IR 抽返 32 位标量返回读宽判据全绿（S1/B1..B5/R1/F1/F2）')
        return 0
    print(f'[FAIL] 失败 {bad} 项')
    return 1


if __name__ == '__main__':
    sys.exit(main())
