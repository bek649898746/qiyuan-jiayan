# -*- coding: utf-8 -*-
"""check_ir_rootfix_2344.py — 语义锚/诊断语言以外共享路径根治判据（legacy/IR 同源 + gcc 金标准）.

最小复现族：
  1. deref_chain_sign      — 嵌套解引用 `**p` 符号性（局部 char**；fix6/fix8/fix12）
  2. var_reuse_meta        — 复用 `_` 前缀函数级临时后，局部变量元数据不再写到上一条目（fix10）
  3. va_arg_shift_snapshot — 重放期重跑 legacy 存扩写入点不得把首遍快照覆 0（fix13，sqlite 形态）
  4. deref_store_reload    — 解引用字节写后重读符号性（fix7）
  5. arg_widen_ir          — 64 位形参实参的 IR 侧扩32（fix5）
  6. char_ptr_param_sign   — 裸 char 形参/指针/全局指针解引用 signed（锚41 同族扩展；fix14）
  7. char_scalar_param_sign— 裸 char 标量形参 signed（锚41 同族扩展；fix14）
  8. char_ptr_global_sign  — 裸 char 全局指针解引用 signed（锚41 同族扩展；fix14）
  9. row_decay_arg_highptr — 结构体成员二维数组行衰做实参不得 movsxd 截断（高地址 0x100000000 复现；fix16）

用法: python -X utf8 scripts/check_ir_rootfix_2344.py --cc qcc_zh_v1.exe
退出码: 0 = 全过；1 = 有违例
"""
from qcc_codegen import ENV_VAR as _QCGEN
import argparse
import hashlib
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

PROBES = {
    'deref_chain_sign': r'''
int f(void) {
  char buf[2];
  char *s;
  char **p;
  buf[0] = -1;
  buf[1] = 0;
  s = buf;
  p = &s;
  return **p;
}
int main(void) { return f() == -1 ? 0 : 1; }
''',
    'var_reuse_meta': r'''
#define ERRBLK() { int _e = 1; char *_s = "x"; if (_e) { (void)_s; } }
int f(void) {
  unsigned long long x;
  ERRBLK();
  ERRBLK();
  ERRBLK();
  ERRBLK();
  x = 200;
  return (x == 200ULL) ? 0 : 1;
}
int main(void) { return f(); }
''',
    'va_arg_shift_snapshot': r'''
#include <stdarg.h>
static int f(int op, ...) {
  va_list ap;
  va_start(ap, op);
  switch (op) {
    case 1: { int x = va_arg(ap, int); return x + 1; }
    case 2: { char *p = va_arg(ap, char *); return p != 0; }
    case 3: { void *q = va_arg(ap, void *); return q != 0; }
  }
  va_end(ap);
  return 0;
}
int main(void) { return f(1, 2); }
''',
    'deref_store_reload': r'''
int f(char *p) {
  *p = -1;
  return *p;
}
int main(void) {
  char c = 0;
  return f(&c) == -1 ? 0 : 1;
}
''',
    'arg_widen_ir': r'''
long long g(long long a, long long b, long long c) { return a + b + c; }
int f(int x) { return (int)g(x, x + 1, x - 1); }
int main(void) { return f(1); }
''',
    'char_ptr_param_sign': r'''
int f(char *p) { return *p; }
int main(void) { char c = -1; return f(&c) == -1 ? 0 : 1; }
''',
    'char_scalar_param_sign': r'''
int f(char c) { return c == -5; }
int main(void) { return f(-5) ? 0 : 1; }
''',
    'char_ptr_global_sign': r'''
char *gp;
int main(void) { char c = -1; gp = &c; return *gp == -1 ? 0 : 1; }
''',
    'row_decay_arg_highptr': r'''
typedef struct { char pad[64]; char grid[32][64]; } T;
unsigned long long probe(char *p) { return (unsigned long long)p; }
int main(void) {
  T *pt = (T *)0x100000000ULL;
  unsigned long long r = probe(pt[1].grid[2]);
  unsigned long long e = 0x100000000ULL + 0x840 + 64 + 128;
  return r == e ? 0 : 1;
}
''',
}


def sh(cmd, env=None, timeout=120, cwd=None):
    try:
        r = subprocess.run(cmd, capture_output=True, timeout=timeout, env=env, cwd=cwd)
        return r.returncode, (r.stdout or b''), (r.stderr or b'')
    except subprocess.TimeoutExpired:
        return -9, b'', b'TIMEOUT'


def norm(b):
    return b.decode('utf-8', 'replace').replace('\r\n', '\n').replace('\r', '\n')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default='qcc_zh_v1.exe')
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(ROOT, a.cc)
    if not os.path.exists(cc):
        print('[ERR] 缺件: %s' % cc)
        return 2
    d = tempfile.mkdtemp(prefix='rootfix2344_')
    env = dict(os.environ)
    env['QCC_RT_PATH'] = os.path.join(ROOT, 'srclib', 'qcc_rt.c')
    bad = []
    for name, src in PROBES.items():
        sp = os.path.join(d, name + '.c')
        open(sp, 'w', encoding='utf-8', newline='\n').write(src)
        hashes = {}
        ok_compile = True
        for mode in ('legacy', 'ir'):
            e = dict(env)
            if mode == 'ir':
                e[_QCGEN] = 'ir'
            else:
                e[_QCGEN] = 'legacy'
            out = os.path.join(d, name + '.' + mode + '.o')
            rc, so, se = sh([cc, sp, '-c', '-o', out], env=e, cwd=d)
            if rc != 0 or not os.path.exists(out):
                ok_compile = False
                hashes[mode] = 'ERR%d %s' % (rc, norm(se)[-160:].replace('\n', ' '))
            else:
                hashes[mode] = hashlib.sha256(open(out, 'rb').read()).hexdigest()[:12]
        same = ok_compile and hashes['legacy'] == hashes['ir']
        # 运行对照：legacy/ir 与 gcc 返回码一致
        outs = {}
        for mode in ('legacy', 'ir'):
            e = dict(env)
            if mode == 'ir':
                e[_QCGEN] = 'ir'
            exe = os.path.join(d, name + '.' + mode + '.exe')
            rc, so, se = sh([cc, sp, '-o', exe], env=e, cwd=d)
            if rc != 0 or not os.path.exists(exe):
                outs[mode] = ('ERR%d' % rc)
            else:
                r2, o2, e2 = sh([exe], env=e, cwd=d)
                outs[mode] = (r2, norm(o2))
        gexe = os.path.join(d, name + '.gcc.exe')
        rc, so, se = sh(['gcc', '-O0', '-w', '-o', gexe, sp], cwd=d)
        if rc == 0 and os.path.exists(gexe):
            r3, o3, e3 = sh([gexe], cwd=d)
            gout = (r3, norm(o3))
        else:
            gout = ('GCC-ERR', norm(se)[-120:])
        run_ok = (outs.get('legacy') == outs.get('ir') == gout)
        detail = ' run: legacy=%s ir=%s gcc=%s' % (outs.get('legacy'), outs.get('ir'), gout)
        ok = same and run_ok
        print('%-24s %s legacy=%s ir=%s%s' % (
            name, 'PASS' if ok else 'FAIL', hashes.get('legacy'), hashes.get('ir'), detail))
        if not ok:
            bad.append(name)
    print('PASS' if not bad else 'FAIL: ' + ','.join(bad))
    return 0 if not bad else 1


if __name__ == '__main__':
    sys.exit(main())
