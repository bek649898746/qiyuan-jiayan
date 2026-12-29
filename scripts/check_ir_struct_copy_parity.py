#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""check_ir_struct_copy_parity.py —— IR 回放 vs legacy 两路字节一致判据（D1575 红① corpus12 根治）

背景（审计 2026-12-23 回执 D1575 §2 红① · 12 文件两路不一致）：
  a) R4-D3 给 legacy 加了「小构值（<=8B）数组元素赋值 / 指针变量基 / 指针参数基 / 成员基」
     的精确块拷贝（`深利(源构宽)`），但 IR 回放（态 32/33/34）没有同步跟进 ⟹
     IR 把源地址 `&源`（低 32 位）当标量值存进元素（真错码），与 legacy 字节不同：
     inftrees / pngrtran / compile / avc / nutenc / vf_bm3d 等 8 文件 DIFF。
  b) D6 删去三元入口 `节长标[数]=0` 复位以保留 cast 的 64 位上下文（`(uint64_t)(1?a:a)`），
     但分支传播写回的 `节长标` 残留在 IR 回放重执行时被当「入口预置上下文」⟹
     真支多一条 `movslq`（rtmpproto / utils 2 文件 DIFF）。

本判据（真编译 · `-c` 两路产物 sha 必须逐字节相同，且 exe 运行语义正确）：
  1. ptr_loop_s4      : `struct code next[(huff>>drop)+fill] = here;`（4B，do-while；inftrees 形态）
  2. ptr_loop_s3      : 3B 构值指针基数组元素赋值（pngrtran 形态）
  3. ptr_incr_var_s4  : `p[i++] = h;`（指针变量基 + 增减索引，态 32）
  4. ptr_loop_s8      : 8B 构值指针参数基元素赋值（avc 形态）
  5. ternary_64_ffmin : `take(a > p + 1 - q ? a : p + 1 - q)`（三元 真支 int vs 假支 ptrdiff 入 64 位形参）
  6. ternary_cast_64  : D6 正控 `(uint64_t)(1 ? a : a)` / `(uint64_t)(0, a)`（a=int16 -1 → 全 1）

用法: python -X utf8 scripts/check_ir_struct_copy_parity.py [--cc qcc_zh_seed.exe]
退出码: 0 = PASS / 1 = FAIL
"""
import argparse
import hashlib
import io
import os
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from qcc_codegen import ENV_VAR as _QCGEN  # noqa: E402

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

PROBES = {
    'ptr_loop_s4': r'''
struct code { unsigned char op; unsigned char bits; unsigned short val; };
void fill(struct code *next, unsigned huff, unsigned drop, unsigned fill) {
    struct code here; here.op=0x11; here.bits=0x22; here.val=0x33;
    do { fill -= 1; next[(huff >> drop) + fill] = here; } while (fill != 0);
}
int main(void){ struct code a[16]; fill(a,4,1,2); return (a[3].op==0x11 && a[3].bits==0x22 && a[3].val==0x33) ? 0 : 1; }
''',
    'ptr_loop_s3': r'''
struct C3 { unsigned char a; unsigned char b; unsigned char c; };
void fill(struct C3 *next, unsigned n) {
    struct C3 here; here.a=1; here.b=2; here.c=3;
    while (n > 0) { n--; next[n + 1] = here; }
}
int main(void){ struct C3 a[8]; int i; for(i=0;i<8;i++){a[i].a=9;a[i].b=9;a[i].c=9;} fill(a,3);
    return (a[1].a==1 && a[1].b==2 && a[1].c==3 && a[2].a==1 && a[3].a==1 && a[0].a==9 && a[0].b==9) ? 0 : 1; }
''',
    'ptr_incr_var_s4': r'''
struct code { unsigned char op; unsigned char bits; unsigned short val; };
void f(struct code *p, int n) { struct code h; int i = 0; h.op=1; h.bits=2; h.val=3; while (i < n) { p[i++] = h; } }
int main(void){ struct code a[8]; int i; for(i=0;i<8;i++){a[i].op=0;} f(a,3); return (a[2].op==1 && a[2].val==3) ? 0 : 1; }
''',
    'ptr_loop_s8': r'''
struct P8 { int x; int y; };
void f(struct P8 *p, int n) { struct P8 h; int i; h.x=7; h.y=8; for(i=0;i<n;i++){ p[i] = h; } }
int main(void){ struct P8 a[4]; int i; for(i=0;i<4;i++){a[i].x=0;a[i].y=0;} f(a,3);
    return (a[2].x==7 && a[2].y==8 && a[3].x==0) ? 0 : 1; }
''',
    'ternary_64_ffmin': r'''
unsigned long take(unsigned long x) { return x; }
int pick(int a, char *p, char *q) { return (int)take(a > p + 1 - q ? a : p + 1 - q); }
int main(void){ char buf[8]; int r = pick(3, buf, buf); return r == 3 ? 0 : 1; }
''',
    'ternary_cast_64': r'''
int main(void) {
    short a = -1;
    unsigned long t = (unsigned long)(1 ? a : a);
    unsigned long c = (unsigned long)(0, a);
    return (t == (unsigned long)-1 && c == (unsigned long)-1) ? 0 : 1;
}
''',
}


def run_one(cc, src, out, mode, cwd, env):
    e = dict(env)
    if mode == 'ir':
        e[_QCGEN] = 'ir'
    else:
        e[_QCGEN] = 'legacy'
    r = subprocess.run([cc, src, '-c', '-o', out], env=e, cwd=cwd, capture_output=True, timeout=180)
    return r.returncode, ((r.stdout or b'') + (r.stderr or b'')).decode('utf-8', 'replace')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default='qcc_zh_seed.exe')
    a = ap.parse_args()
    cc = os.path.abspath(a.cc)
    if not os.path.exists(cc):
        print('[RED] 缺编译器: %s' % cc)
        return 1
    w = tempfile.mkdtemp(prefix='chk_ircopy_')
    env = dict(os.environ)
    env['QCC_RT_PATH'] = os.path.join(REPO, 'srclib', 'qcc_rt.c')
    for k in (_QCGEN, 'QCC_TEST_BIN', 'QCC_DOM', 'QCC_DUMP', 'QCC_SSA', 'QCC_RA'):
        env.pop(k, None)
    bad = []
    try:
        for name, src in PROBES.items():
            p = os.path.join(w, name + '.c')
            io.open(p, 'w', encoding='utf-8', newline='\n').write(src if src.endswith('\n') else src + '\n')
            sh = {}
            err = ''
            for mode in ('legacy', 'ir'):
                o = os.path.join(w, '%s_%s.o' % (name, mode))
                rc, txt = run_one(cc, p, o, mode, REPO, env)
                if rc != 0:
                    sh[mode] = 'RC%d' % rc
                    err = txt[:200]
                else:
                    sh[mode] = hashlib.sha256(open(o, 'rb').read()).hexdigest()[:8]
            # exe semantics (both paths)
            rr = {}
            for mode in ('legacy', 'ir'):
                e = dict(env)
                if mode == 'ir':
                    e[_QCGEN] = 'ir'
                exe = os.path.join(w, '%s_%s.exe' % (name, mode))
                r = subprocess.run([cc, p, '-o', exe], env=e, cwd=REPO, capture_output=True, timeout=180)
                if r.returncode != 0:
                    rr[mode] = ('compile_rc', r.returncode)
                else:
                    q = subprocess.run([exe], capture_output=True, timeout=60)
                    rr[mode] = ('run_rc', q.returncode)
            ok = (sh['legacy'] == sh['ir'] and not str(sh['legacy']).startswith('RC')
                  and rr['legacy'] == ('run_rc', 0) and rr['ir'] == ('run_rc', 0))
            print('%-18s legacy=%s ir=%s run_legacy=%s run_ir=%s  %s%s' % (
                name, sh['legacy'], sh['ir'], rr['legacy'], rr['ir'],
                'OK' if ok else '★FAIL', ('  ' + err) if (not ok and err) else ''))
            if not ok:
                bad.append(name)
    finally:
        shutil.rmtree(w, ignore_errors=True)
    if bad:
        print('[RED] IR/legacy 两路不一致或语义错: %s' % ', '.join(bad))
        return 1
    print('== IR 小构值块拷贝 + 三元回放幂等 判据: PASS（6 探针 · 两路 sha 逐字节一致 + 运行语义正确）==')
    return 0


if __name__ == '__main__':
    sys.exit(main())
