#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""check_div_pow2.py — S3-2 刀9 判据: 除/模 2 的幂 (32 位; 有符号带偏置, 截断向零)

断言 (独立生成 C 探针, 用 --cc 编译运行; 值对照 Python C 语义模型):
  正例: int x/8, x%8, unsigned x/8u, x%8u  (有/无符号各 2 探针; 覆盖 -1/8=-1、-9%8=-1、INT_MIN/INT_MAX 等 16 值)
        及 k=4/16/30; f 内不得出现 整除/无符号除/取余 mnemonic;
  文本路径: 同一探针 `-S` 后用 asm_zh 汇编, 运行输出与 `-o` 一致 (asm_zh 算术右移 imm 形态);
  负例: x/3、x%5 仍走除法且值正确 (非 2 幂不折); g(x)/8 保留 g 调用与副作用; (y++)/8 保留 ++.
退出码: 0 = PASS / 1 = FAIL / 2 = 环境问题
"""
import argparse, os, re, shutil, subprocess, sys, tempfile
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
I32 = lambda v: ((v + 2**31) % 2**32) - 2**31
U32 = lambda v: v & 0xFFFFFFFF
def tdiv(a, b):
    q = abs(a) // abs(b)
    return -q if (a < 0) ^ (b < 0) else q
def trel(a, b): return a - tdiv(a, b) * b

SV = [7, -1, -8, -9, 15, 16, -16, -2147483648, 2147483647, 123456, -123456, 0, 1, -2147483647, 1023, -1023]
UV = [0, 1, 7, 8, 9, 0xFFFFFFFF, 0x80000000, 123456789, 0xFFFFFFF8, 0x7FFFFFFF]
CASES = [
    ('sdiv8', 'int f(int x){return x/8;}\n', 'int', lambda v: tdiv(v, 8), True),
    ('smod8', 'int f(int x){return x%8;}\n', 'int', lambda v: trel(v, 8), True),
    ('udiv8', 'unsigned f(unsigned x){return x/8u;}\n', 'unsigned', lambda v: U32(v) >> 3, True),
    ('umod8', 'unsigned f(unsigned x){return x%8u;}\n', 'unsigned', lambda v: U32(v) & 7, True),
    ('sdiv4', 'int f(int x){return x/4;}\n', 'int', lambda v: tdiv(v, 4), True),
    ('smod16', 'int f(int x){return x%16;}\n', 'int', lambda v: trel(v, 16), True),
    ('udiv16', 'unsigned f(unsigned x){return x/16u;}\n', 'unsigned', lambda v: U32(v) >> 4, True),
    ('umod4', 'unsigned f(unsigned x){return x%4u;}\n', 'unsigned', lambda v: U32(v) & 3, True),
    ('sdiv30', 'int f(int x){return x/1073741824;}\n', 'int', lambda v: tdiv(v, 1 << 30), True),
    ('sdiv_expr', 'int f(int x){return x/(1<<3);}\n', 'int', lambda v: tdiv(v, 8), False),  # 复合常量式: 只验值
]
NEGS = [
    ('neg_div3', '#include <stdio.h>\nint f(int x){return x/3;}\nint main(void){printf("%d %d\\n", f(-9), f(10)); return 0;}\n', '-3 3'),
    ('neg_mod5', '#include <stdio.h>\nint f(int x){return x%5;}\nint main(void){printf("%d %d\\n", f(-9), f(10)); return 0;}\n', '-4 0'),
    ('neg_call', '#include <stdio.h>\nstatic int c; int g(int x){c++; return x;}\nint f(int x){return g(x)/8;}\nint main(void){int r=f(-9); printf("%d %d\\n", r, c); return 0;}\n', '-1 1'),
    ('neg_postinc', '#include <stdio.h>\nint main(void){int y=8; int r=(y++)/8; printf("%d %d\\n", r, y); return 0;}\n', '1 9'),
    ('ll_sdiv8', '#include <stdio.h>\nlong long f(long long x){return x/8;}\nint main(void){printf("%lld %lld\\n", f(-9000000000000000001LL), f(9000000000000000001LL)); return 0;}\n', '-1125000000000000000 1125000000000000000'),
]
DIV_MN = ('整除', '无符号除', '取余')

def src_for(body, vals, typ):
    arr = ', '.join(('%d' % v) if typ == 'int' else ('%uu' % v) for v in vals)
    n = len(vals)
    if typ == 'int':
        main = 'int main(void){ int xs[] = {' + arr + '}; int i; for (i = 0; i < ' + str(n) + '; i++) printf("%d %d\\n", xs[i], f(xs[i])); return 0; }\n'
    else:
        main = 'int main(void){ unsigned xs[] = {' + arr + '}; int i; for (i = 0; i < ' + str(n) + '; i++) printf("%u %u\\n", xs[i], f(xs[i])); return 0; }\n'
    return '#include <stdio.h>\n' + body + main

def f_insns(asm_path):
    out = []; on = False
    if not os.path.exists(asm_path): return out
    for l in open(asm_path, encoding='utf-8', errors='replace'):
        l = l.rstrip('\n')
        if l.startswith('f:'): on = True; continue
        if re.match(r'^[A-Za-z_][A-Za-z0-9_]*:', l) or l.startswith('; ==='):
            if on: break
            continue
        if on and l.strip() and not l.strip().startswith(';'):
            out.append(l.strip())
            if l.strip() == '返回': break
    return out

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default='qcc_zh_seed.exe')
    ap.add_argument('--asm-zh', default=os.path.join(ROOT, 'asm_zh.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(ROOT, a.cc)
    asmzh = a.asm_zh if os.path.isabs(a.asm_zh) else os.path.join(ROOT, a.asm_zh)
    for x in (cc, asmzh):
        if not os.path.exists(x): print('[环境] 缺:', x); return 2
    wd = tempfile.mkdtemp(prefix='qcc_divpow2_')
    env = dict(os.environ)
    for k in list(env):
        if k.startswith('QCC_'): env.pop(k, None)
    env['QCC_RT_PATH'] = os.path.join(ROOT, 'srclib', 'qcc_rt.c')
    bad = []
    try:
        for tag, body, typ, fn, fold in CASES:
            vals = SV if typ == 'int' else UV
            src = os.path.join(wd, tag + '.c')
            open(src, 'w', encoding='ascii', newline='\n').write(src_for(body, vals, typ))
            exe = os.path.join(wd, tag + '.exe')
            r = subprocess.run([cc, src, '-o', exe], cwd=ROOT, env=env, capture_output=True, timeout=60)
            if r.returncode:
                bad.append(tag + ' compile'); continue
            rr = subprocess.run([exe], capture_output=True, timeout=10)
            got = [l.strip() for l in rr.stdout.decode('utf-8', 'replace').strip().splitlines() if l.strip()]
            exp = []
            for v in vals:
                e = fn(v)
                exp.append(('%d %d' % (v, I32(e))) if typ == 'int' else ('%u %u' % (U32(v), U32(e))))
            ok = (got == exp)
            ab = os.path.join(wd, tag)
            subprocess.run([cc, '-S', src, '-o', ab], cwd=ROOT, env=env, capture_output=True, timeout=60)
            fl = f_insns(ab + '.asm')
            divmn = [m for m in DIV_MN if any(m in x for x in fl)]
            if fold and divmn: ok = False
            print('%-10s vals=%2d values_ok=%s f_ins=%2d div_mn=%s %s' % (tag, len(vals), got == exp, len(fl), divmn or '-', 'OK' if ok else 'FAIL'))
            if not ok:
                bad.append(tag)
                for i, (x, y) in enumerate(zip(exp, got)):
                    if x != y: print('   val[%d] exp=%r got=%r' % (i, x, y)); break
        # -S text path + asm_zh
        for tag in ('sdiv8', 'smod8', 'udiv8', 'umod8'):
            src = os.path.join(wd, tag + '.c'); ab = os.path.join(wd, tag + '_txt')
            r = subprocess.run([cc, '-S', src, '-o', ab], cwd=ROOT, env=env, capture_output=True, timeout=60)
            r2 = subprocess.run([asmzh, ab + '.asm', '-o', ab + '.exe'], cwd=ROOT, env=env, capture_output=True, timeout=60)
            ok = (r.returncode == 0 and r2.returncode == 0)
            if ok:
                o1 = subprocess.run([ab + '.exe'], capture_output=True, timeout=10).stdout
                o0 = subprocess.run([os.path.join(wd, tag + '.exe')], capture_output=True, timeout=10).stdout
                ok = (o1 == o0)
            print('%-10s -S + asm_zh rc=%d/%d same=%s %s' % (tag, r.returncode, r2.returncode, ok, 'OK' if ok else 'FAIL'))
            if not ok: bad.append(tag + ':asmzh')
        for tag, txt, exp in NEGS:
            src = os.path.join(wd, tag + '.c'); open(src, 'w', encoding='ascii', newline='\n').write(txt)
            exe = os.path.join(wd, tag + '.exe')
            r = subprocess.run([cc, src, '-o', exe], cwd=ROOT, env=env, capture_output=True, timeout=60)
            if r.returncode:
                bad.append(tag + ' compile'); print(tag, 'COMPILE FAIL'); continue
            rr = subprocess.run([exe], capture_output=True, timeout=10)
            got = rr.stdout.decode('utf-8', 'replace').strip()
            ok = (got == exp)
            print('%-11s out=%-42r exp=%-42r %s' % (tag, got, exp, 'OK' if ok else 'FAIL'))
            if not ok: bad.append(tag)
    finally:
        shutil.rmtree(wd, ignore_errors=True)
    print('VERDICT:', 'PASS' if not bad else 'FAIL', bad)
    return 0 if not bad else 1

if __name__ == '__main__':
    sys.exit(main())
