# -*- coding: utf-8 -*-
"""R5 shared front-end closure gates (real shipped qcc vs gcc -O0 baseline):
  1) C-mode double->int struct field assignment must be accepted (A9002 only in Jiayan mode).
  2) Self-referential function macro residual must not be re-expanded in second pass (no false A6068).
  3) Unnamed array parameter in a prototype (`unsigned char [20]`) is a legal abstract declarator.
  4) One-parameter function macro called with empty parens supplies one empty argument (C11 6.10.3p4).
Usage: python -X utf8 scripts/check_r5_frontend_gates.py [--cc qcc_zh_v2.exe]
Exit 0 = all legacy/IR outputs match gcc; 1 = any mismatch.
"""
from qcc_codegen import ENV_VAR as _QCGEN
import argparse, os, subprocess, sys, tempfile, shutil

QJ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CASES = {
    'field_double_assign': r'''#include <stdio.h>
struct S { int x; };
int main(void) {
    struct S s;
    double d = 1.5;
    s.x = d;
    printf("%d\n", s.x);
    return 0;
}
''',
    'mkdir_selfref': r'''#include <stdio.h>
int wrap(const char *p) { return (unsigned char)p[0]; }
#define wrap(a, b) wrap(a)
int main(void) {
    printf("%d\n", wrap("A", 1));
    return 0;
}
''',
    'unnamed_array_param': r'''#include <stdio.h>
int f(unsigned char [20]);
int main(void) {
    unsigned char a[20];
    int i;
    for (i = 0; i < 20; i++) a[i] = 0;
    a[1] = 7;
    printf("%d\n", f(a));
    return 0;
}
int f(unsigned char p[20]) { return p[1]; }
''',
    'empty_arg_macro': r'''#include <stdio.h>
#define STR(x) #x
int main(void) {
    const char *s = STR();
    printf("%d\n", (int)(unsigned char)s[0]);
    return 0;
}
''',
    'call_arg_double_to_int': r'''#include <stdio.h>
int f(int x) { return x; }
int main(void) {
    double d = 1.5;
    printf("%d\n", f(d));
    return 0;
}
''',
    'deref_double_to_int': r'''#include <stdio.h>
int main(void) {
    int x = 0;
    int *p = &x;
    double d = 2.75;
    *p = d;
    printf("%d\n", x);
    return 0;
}
''',
    'member_chain_double_to_int': r'''#include <stdio.h>
struct A { int v; };
struct B { struct A a; };
int main(void) {
    struct B b;
    double d = 3.9;
    b.a.v = d;
    printf("%d\n", b.a.v);
    return 0;
}
''',
    'float_ptr_array_param': r'''#include <stdio.h>
static int g(float *p) { return p != 0; }
static int f(float *a[2]) { return g(a[0]); }
int main(void) {
    float x = 1.5f;
    float *arr[2];
    arr[0] = &x; arr[1] = 0;
    printf("%d\n", f(arr));
    return 0;
}
''',
    'float_ptr_array_row': r'''#include <stdio.h>
static int h(float *a[2]) { return a != 0; }
struct S { float *plane[3][4]; };
int main(void) {
    struct S s;
    float x[4];
    s.plane[0][0] = x;
    printf("%d\n", h(s.plane[0] + 1) * 10 + h(s.plane[0]));
    return 0;
}
''',
}

def run(cmd, cwd=None, env=None, timeout=120):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, timeout=timeout, env=env)
    return r.returncode, (r.stdout or b'').decode('utf-8', 'replace').replace('\r', '')

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(QJ, 'qcc_zh_v2.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(QJ, a.cc)
    outd = tempfile.mkdtemp(prefix='r5_gates_')
    fails = []
    try:
        for name, code in CASES.items():
            src = os.path.join(outd, name + '.c')
            open(src, 'w', encoding='ascii').write(code)
            ge = os.path.join(outd, name + '.gcc.exe')
            rc, _ = run(['gcc', '-O0', '-w', '-std=gnu11', '-o', ge, src])
            rg, og = run([ge]) if rc == 0 else (-1, '')
            res = {}
            for mode in ('leg', 'ir'):
                env = dict(os.environ)
                env['QCC_RT_PATH'] = os.path.join(QJ, 'srclib', 'qcc_rt.c')
                if mode == 'ir':
                    env[_QCGEN] = 'ir'
                else:
                    env[_QCGEN] = 'legacy'
                qe = os.path.join(outd, name + '.' + mode + '.exe')
                r = subprocess.run([cc, src, '-o', qe], cwd=QJ, capture_output=True, timeout=120, env=env)
                if r.returncode != 0 or not os.path.exists(qe):
                    msg = ((r.stdout or b'') + (r.stderr or b'')).decode('utf-8', 'replace')
                    er = [l for l in msg.splitlines() if '[ERR]' in l]
                    res[mode] = (r.returncode, 'COMPILE-FAIL ' + (er[0] if er else msg[-120:]).strip())
                else:
                    res[mode] = run([qe])
            ok = (rg == 0 and res['leg'] == (rg, og) and res['ir'] == (rg, og))
            print('%-22s gcc=(%d,%r) leg=(%r) ir=(%r) %s' % (name, rg, og, res['leg'], res['ir'], 'PASS' if ok else 'FAIL'))
            if not ok:
                fails.append(name)
    finally:
        shutil.rmtree(outd, ignore_errors=True)
    print('R5_FRONTEND_GATES: %s (PASS=%d FAIL=%d)' % ('PASS' if not fails else 'FAIL', len(CASES) - len(fails), len(fails)))
    return 1 if fails else 0

if __name__ == '__main__':
    sys.exit(main())
