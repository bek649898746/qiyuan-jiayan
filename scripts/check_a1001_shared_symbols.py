#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""check_a1001_shared_symbols —— A1001 共享声明/受控系统符号路径判据（2026-12-15）。

验证：
  ① C 标准库 / POSIX / Windows / GCC atomic 共享符号面（strtof、strtold、UINT64_C、ioctl、
     _wsopen、InitializeSRWLock 等）在 -c 与完整编译下不再报 A1001；
  ② strtof / strtold / strtod 运行期结果正确（共享运行库包装路径，不是按测试特判）；
  ③ 真·未声明标识符仍被 A1001 响亮拒绝（负例必须 rc!=0 且含 A1001）。

用法: python scripts/check_a1001_shared_symbols.py [--cc qcc_zh_v1.exe]
退出码: 0 全过 / 1 有红
"""
import argparse
import io
import os
import shutil
import subprocess
import sys
import tempfile

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def run(cmd, cwd=ROOT, timeout=180):
    e = dict(os.environ)
    e['QCC_RT_PATH'] = os.path.join(ROOT, 'srclib', 'qcc_rt.c')
    try:
        r = subprocess.run(cmd, cwd=cwd, capture_output=True, timeout=timeout, env=e)
        out = ((r.stdout or b'') + (r.stderr or b'')).decode('utf-8', 'replace')
        return r.returncode, out
    except subprocess.TimeoutExpired:
        return 124, 'TIMEOUT'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default='qcc_zh_v1.exe')
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(ROOT, a.cc)
    if not os.path.exists(cc):
        print('[SKIP] 缺编译器: %s' % cc)
        return 2

    work = tempfile.mkdtemp(prefix='qcc_a1001_')
    red = []

    def comp(name, src, flags, want_rc, check=None):
        c = os.path.join(work, name + '.c')
        io.open(c, 'w', encoding='utf-8', newline='\n').write(src)
        rc, txt = run([cc, c] + flags)
        ok = (rc == want_rc) and (check is None or check(txt))
        print('[%s] %s rc=%d (期望 %d)%s' % ('PASS' if ok else 'FAIL', name, rc, want_rc,
              '' if ok else ' : ' + (txt.strip().splitlines()[:1][0][:140] if txt.strip() else '')))
        if not ok:
            red.append(name)
        return rc, txt

    try:
        pos = (
            '#include <stdlib.h>\n'
            '#include <inttypes.h>\n'
            '#include <sys/ioctl.h>\n'
            '#include <windows.h>\n'
            'int f(void){\n'
            '  float x = strtof("1.5", 0);\n'
            '  long double y = strtold("2.5", 0);\n'
            '  unsigned long long z = UINT64_C(7);\n'
            '  int a = ioctl(1, 0, 0);\n'
            '  int b = _wsopen("x", 0, 0, 0);\n'
            '  int c = _getpid();\n'
            '  int d = dup(0);\n'
            '  int e = closedir(0);\n'
            '  int g = clock_gettime(0, 0);\n'
            '  long long h = _fstati64("x", 0);\n'
            '  SRWLOCK lk; InitializeSRWLock(&lk);\n'
            '  int i = GetConsoleMode(0, 0);\n'
            '  void *p = GlobalAlloc(0, 16);\n'
            '  int j = lstrlenA("x");\n'
            '  int k = __atomic_add_fetch(0, 1, 0);\n'
            '  return (int)x + (int)y + (int)z + a + b + c + d + e + g + (int)h + i + j + k\n'
            '         + (p != 0);\n'
            '}\n'
            'int main(void){ return f(); }\n'
        )
        comp('shared_symbols_compile', pos, ['-c', '-o', os.path.join(work, 'p.o')], 0,
             lambda t: 'A1001' not in t)

        rt = (
            '#include <stdio.h>\n#include <stdlib.h>\n'
            'int main(void){\n'
            '  float f = strtof("1.5", 0);\n'
            '  double d = strtod("2.25", 0);\n'
            '  long double ld = strtold("3.5", 0);\n'
            '  printf("%.2f %.2f %.2f\\n", (double)f, d, (double)ld);\n'
            '  return (f == 1.5f && d == 2.25 && ld == 3.5L) ? 0 : 1;\n'
            '}\n'
        )
        exe = os.path.join(work, 'rt.exe')
        comp('strtod_family_compile_run', rt, ['-o', exe], 0, lambda t: 'A1001' not in t)
        if os.path.exists(exe):
            rrc, rout = run([exe])
            ok = rrc == 0 and '1.50 2.25 3.50' in rout
            print('[%s] strtod_family_run rc=%d out=%r' % ('PASS' if ok else 'FAIL', rrc, rout.strip()[:80]))
            if not ok:
                red.append('strtod_family_run')

        neg = 'int main(void){ return totally_undeclared_xyz(1); }\n'
        comp('undeclared_negative', neg, ['-o', os.path.join(work, 'neg.exe')], 1,
             lambda t: 'A1001' in t and 'totally_undeclared_xyz' in t)
    finally:
        shutil.rmtree(work, ignore_errors=True)

    print('=' * 68)
    if red:
        print('A1001 共享符号判据: FAIL -> %s' % red)
        return 1
    print('A1001 共享符号判据: PASS（共享声明面编译通过 + strtof/strtold 运行正确 + 未声明仍 A1001）')
    return 0


if __name__ == '__main__':
    sys.exit(main())
