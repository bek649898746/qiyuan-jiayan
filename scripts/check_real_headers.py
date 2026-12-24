#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""check_real_headers —— 真读系统头四关 + `__builtin_va_list` 闭环判据（2026-12-15）。

四关（对真实 mingw-w64 / GCC 内部头，不跳过）：
  1 路径：`<stdio.h>`、`<vadefs.h>`、`<stdlib.h>`、`<stdarg.h>` 等真实头可找到并展开
  2 身份：`__GNUC__` 等编译器身份宏就位（`vadefs.h` 不再 `#error VARARGS not implemented`）
  3 扩展语法：`__attribute__` / `__declspec` / `__extension__` 等真实头常见扩展可解析
  4 内建类型：`__builtin_va_list`、`__builtin_va_start/arg/end` 可用
同时守住：
  · 默认白名单路径（不加 -I）编译+运行不回归；
  · 真实 `<stdarg.h>` 与真实 `<vadefs.h>` 两条 varargs 路径运行结果都正确（sum=6）；
  · 真实头翻译单元（stdio/stdlib/string）编译+运行输出 `42-ok 5`；
  · 14 个真实头逐个头文件可编译（rc=0）。

用法: python scripts/check_real_headers.py [--cc qcc_zh_v1.exe]
退出码: 0 全过 / 1 有红 / 2 环境缺（无 mingw 头）
"""
import argparse
import glob
import io
import os
import shutil
import subprocess
import sys
import tempfile

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

INC_CANDIDATES = [
    r'C:\mingw-w64\x86_64-w64-mingw32\include',
    r'C:\mingw-w64\x86_64-w64-mingw32\x86_64-w64-mingw32\include',
]


def find_gcc_inc():
    pats = [
        r'C:\mingw-w64\lib\gcc\x86_64-w64-mingw32\*\include',
        r'C:\mingw-w64\lib\gcc\x86_64-w64-mingw32\*\include-fixed',
    ]
    for p in pats:
        hits = sorted(glob.glob(p))
        if hits:
            return hits[-1]
    return None


def run(cmd, cwd=ROOT, timeout=180, env=None):
    e = dict(os.environ)
    e['QCC_RT_PATH'] = os.path.join(ROOT, 'srclib', 'qcc_rt.c')
    if env:
        e.update(env)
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
    inc = next((p for p in INC_CANDIDATES if os.path.isdir(p)), None)
    if not inc:
        print('[SKIP] 缺 mingw-w64 头目录')
        return 2
    gccinc = find_gcc_inc()
    if not gccinc:
        print('[SKIP] 缺 mingw GCC 内部头目录')
        return 2

    work = tempfile.mkdtemp(prefix='qcc_real_headers_')
    red = []

    def compile_run(name, src, extra, expect_out, expect_rc=0, run_it=True):
        c = os.path.join(work, name + '.c')
        exe = os.path.join(work, name + '.exe')
        io.open(c, 'w', encoding='utf-8', newline='\n').write(src)
        rc, txt = run([cc, c, '-o', exe] + extra)
        if rc != 0:
            print('[FAIL] %s 编译 rc=%d: %s' % (name, rc, txt.strip().splitlines()[:1]))
            red.append(name + ' compile')
            return
        if not run_it:
            print('[PASS] %s 编译 rc=0' % name)
            return
        rrc, rout = run([exe])
        ok = (rrc == expect_rc) and (expect_out is None or expect_out in rout)
        print('[%s] %s 运行 rc=%d out=%r' % ('PASS' if ok else 'FAIL', name, rrc, rout.strip()[:80]))
        if not ok:
            red.append(name + ' run')

    try:
        # ① 默认白名单路径（无 -I）
        compile_run('whitelist_default',
                    '#include <stdio.h>\nint main(void){ printf("hi\\n"); return 0; }\n',
                    [], 'hi')
        # ② 真实路径 + 身份宏（vadefs.h 不再 #error VARARGS）
        compile_run('real_vadefs',
                    '#include <vadefs.h>\nint main(void){ return 0; }\n',
                    ['-I', inc], None)
        # ③ 真实头翻译单元
        compile_run('real_tu',
                    '#include <stdio.h>\n#include <stdlib.h>\n#include <string.h>\n'
                    'int main(void){ char b[64]; sprintf(b, "%d-%s", 42, "ok"); '
                    'printf("%s %d\\n", b, (int)strlen(b)); return 0; }\n',
                    ['-I', inc, '-I', gccinc], '42-ok 5')
        # ④ 真实 <vadefs.h> 的 __gnuc_va_list / _crt_va_* 路径
        compile_run('real_vadefs_va',
                    '#include <stdio.h>\n#include <vadefs.h>\n'
                    'static int sum(int n, ...) { __gnuc_va_list ap; _crt_va_start(ap, n); '
                    'int s = 0; for (int i = 0; i < n; i++) s += _crt_va_arg(ap, int); '
                    '_crt_va_end(ap); return s; }\n'
                    'int main(void){ int r = sum(3, 1, 2, 3); printf("sum=%d\\n", r); '
                    'return r == 6 ? 0 : 1; }\n',
                    ['-I', inc], 'sum=6')
        # ⑤ 真实 <stdarg.h> 的 va_list / va_start / va_arg 路径
        compile_run('real_stdarg_va',
                    '#include <stdio.h>\n#include <stdarg.h>\n'
                    'static int sum(int n, ...) { va_list ap; va_start(ap, n); '
                    'int s = 0; for (int i = 0; i < n; i++) s += va_arg(ap, int); '
                    'va_end(ap); return s; }\n'
                    'int main(void){ int r = sum(3, 1, 2, 3); printf("sum=%d\\n", r); '
                    'return r == 6 ? 0 : 1; }\n',
                    ['-I', inc, '-I', gccinc], 'sum=6')

        # ⑥ 逐真实头编译（14 个头）
        hs = ['vadefs.h', '_mingw.h', 'corecrt.h', 'corecrt_stdio_config.h', 'stdio.h',
              'string.h', 'ctype.h', 'stddef.h', 'stdlib.h', 'malloc.h', 'mm_malloc.h',
              'time.h', 'wchar.h', 'errno.h', 'stdarg.h']
        for h in hs:
            c = os.path.join(work, 'hdr.c')
            io.open(c, 'w', encoding='utf-8', newline='\n').write('#include <%s>\nint main(void){return 0;}\n' % h)
            rc, txt = run([cc, c, '-o', os.path.join(work, 'hdr.exe'), '-I', inc, '-I', gccinc])
            ok = rc == 0
            print('[%s] 真头 <%s> rc=%d%s' % ('PASS' if ok else 'FAIL', h, rc,
                  '' if ok else ' : ' + (txt.strip().splitlines()[:1][0][:120] if txt.strip() else '')))
            if not ok:
                red.append('header ' + h)
    finally:
        shutil.rmtree(work, ignore_errors=True)

    print('=' * 68)
    if red:
        print('真读系统头判据: FAIL -> %s' % red)
        return 1
    print('真读系统头判据: PASS（白名单不回归 + 路径/身份/扩展/__builtin_va_list 四关 + 真实头 varargs 闭环）')
    return 0


if __name__ == '__main__':
    sys.exit(main())
