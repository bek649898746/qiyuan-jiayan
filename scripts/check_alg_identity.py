#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""check_alg_identity.py — S3-1 刀8 判据: 代数恒等式 (x*0/x*1/x+0/x-0/x|0/x^0/x<<0/x>>0)

断言 (用 --cc 编译每个独立探针; 运行结果 == 期望; asm 中 f 内目标助记符消失):
  正例: int x*0 -> 0 常量; int x*1/x+0/x-0/x|0/x^0/x<<0/x>>0 无对应算术助记符;
        unsigned x*0u -> 常量 0; long long x<<0 无 左移;
  负例: f(x)*0 必须保留对 f 的调用且仍执行副作用 (out '0 1');
        (x++)*0 保留 ++ 副作用 (out '6');
        unsigned char c*1 (整型提升, 结果 int) 结果仍 250 (不折);
        long long x*1 结果正确 -1234567890123.
退出码: 0 = PASS / 1 = FAIL / 2 = 环境问题
"""
import argparse, os, re, shutil, subprocess, sys, tempfile
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HDR = '#include <stdio.h>\n'
CASES = [
    ('mul0', 'int f(int x){return x*0;}\n', 'f', '乘', '%d %d\n', '0 0', 'f(7), f(-3)'),
    ('mul1', 'int f(int x){return x*1;}\n', 'f', '乘', '%d %d\n', '7 -3', 'f(7), f(-3)'),
    ('add0', 'int f(int x){return x+0;}\n', 'f', '加 ', '%d %d\n', '7 -3', 'f(7), f(-3)'),
    ('or0', 'int f(int x){return x|0;}\n', 'f', '或 ', '%d %d\n', '7 -3', 'f(7), f(-3)'),
    ('shl0', 'int f(int x){return x<<0;}\n', 'f', '左移', '%d %d\n', '7 -3', 'f(7), f(-3)'),
    ('sub0', 'int f(int x){return x-0;}\n', 'f', '减 ', '%d %d\n', '7 -3', 'f(7), f(-3)'),
    ('xor0', 'int f(int x){return x^0;}\n', 'f', '异或', '%d %d\n', '7 -3', 'f(7), f(-3)'),
    ('shr0', 'int f(int x){return x>>0;}\n', 'f', '右移', '%d %d\n', '7 -3', 'f(7), f(-3)'),
    ('u_mul0', 'unsigned f(unsigned x){return x*0u;}\n', 'f', '乘', '%u %u\n', '0 0', 'f(7u), f(3u)'),
    ('ll_shl0', 'long long f(long long x){return x<<0;}\n', 'f', '左移', '%lld %lld\n', '7 -3', 'f(7), f(-3)'),
]
NEGS = [
    ('neg_call', 'static int c; int f(int x){c++; return x;}\nint g(int x){return f(x)*0;}\n',
     'int main(void){int r=g(5); printf("%d %d\\n", r, c); return 0;}\n', '0 1', 'g'),
    ('neg_postinc', 'int g(int x){int r=(x++)*0; return r*10+x;}\n',
     'int main(void){printf("%d\\n", g(5)); return 0;}\n', '6', None),
    ('neg_uchar', 'static unsigned char c=250; int g(void){return c*1;}\n',
     'int main(void){printf("%d\\n", g()); return 0;}\n', '250', None),
    ('neg_ll', 'long long g(long long x){return x*1;}\n',
     'int main(void){printf("%lld\\n", g(-1234567890123LL)); return 0;}\n', '-1234567890123', None),
]
# S-4-fix / 刀8-fix / 修复轮二 (cast-chain) 回归探针 (2026-12-25 虾米):
#   cast_const   = 透明 cast 常量 (0-1 负号 节点 带 cast 标志) 的 符号/宽度 折叠 + 嵌套 cast 链
#                  (单层 6 式 + 嵌套链 (long long)(unsigned)-1 等 6 式 + 运行期变量链 f14/f15; gcc -O0 期望)
#   narrow_promo = 折成左子 (fold-to-x) 时 结果类型 必须 按 C 整型提升 (u8/u16 提升 有符号 int),
#                  不得 抄 子节点 raw 节无符号 (否则 (c*1)<-1 误真); 同时 正例 u32 无符 须 保持
RUNS = [
    ('cast_const',
     '#include <stdio.h>\n'
     'unsigned f1(void){return ((unsigned)-1)>>28;}\n'
     'int f2(void){return (unsigned)-1/2;}\n'
     'int f3(void){return (unsigned)-1%3;}\n'
     'int f4(void){return ((unsigned)-1)>0;}\n'
     'unsigned long long f5(void){return (unsigned long long)-1>>60;}\n'
     'int f6(void){return ((long long)-1)<1u;}\n'
     'long long f7(void){return (long long)(unsigned)-1;}\n'
     'unsigned long long f8(void){return (unsigned long long)(unsigned)-1;}\n'
     'long long f9(void){return (long long)(unsigned)(2*3-10);}\n'
     'unsigned long long f10(void){return ((unsigned long long)(unsigned)-1)>>60;}\n'
     'int f11(void){return (long long)(unsigned)-1 > 0;}\n'
     'unsigned long long f12(void){return (unsigned long long)(unsigned)(1-2);}\n'
     'unsigned long long f13(void){return (unsigned long long)(unsigned)0x100000000ULL;}\n'
     'long long f14(int i){return (long long)(unsigned)(i-1);}\n'
     'long long f15(unsigned u){return (long long)(int)(unsigned)u;}\n'
     'int main(void){printf("%u %d %d %d %llu %d\\n", f1(), f2(), f3(), f4(), f5(), f6());'
     ' printf("%lld %llu %lld %llu %d %llu %llu %lld %lld\\n",'
     ' f7(), f8(), f9(), f10(), f11(), f12(), f13(), f14(0), f15(0x80000000u)); return 0;}\n',
     '15 2147483647 0 1 15 1\n4294967295 4294967295 4294967292 0 1 4294967295 0 4294967295 -2147483648',
     [('f1', '右移', 0), ('f5', '右移', 0), ('f7', '减 ', 0), ('f9', '减 ', 0), ('f9', '乘', 0),
      ('f10', '右移', 0)]),
    ('narrow_promo',
     '#include <stdio.h>\n'
     'int g1(unsigned char c){return (c*1) < -1;}\n'
     'int g2(unsigned char c){return (c+0) < -1;}\n'
     'int g3(unsigned char c){return (c-0) < -1;}\n'
     'int g4(unsigned char c){return (c|0) < -1;}\n'
     'int g5(unsigned char c){return (c^0) < -1;}\n'
     'int g6(unsigned char c){return (c<<0) < -1;}\n'
     'int g7(unsigned char c){return (c>>0) < -1;}\n'
     'int h1(unsigned short u){return (u*1) < -1;}\n'
     'int h2(unsigned short u){return (u+0) < -1;}\n'
     'int h3(unsigned short u){return (u|0) < -1;}\n'
     'int h4(unsigned short u){return (u<<0) < -1;}\n'
     'int v1(unsigned char c){return c*1;}\n'
     'int v2(unsigned short u){return u+0;}\n'
     'int u1(unsigned u){return u*1 < -1;}\n'
     'int main(void){printf("%d %d %d %d %d %d %d %d %d %d %d %d %d %d\\n",'
     ' g1(3),g2(3),g3(3),g4(3),g5(3),g6(3),g7(3),h1(5),h2(5),h3(5),h4(5),v1(3),v2(5),u1(3)); return 0;}\n',
     '0 0 0 0 0 0 0 0 0 0 0 3 5 1',
     [('g1', '乘', 0), ('g6', '左移', 0), ('g7', '右移', 0), ('h1', '乘', 0)]),
]


def func_insns(asm_path, fn):
    if not os.path.exists(asm_path):
        return None
    funcs = {}; cur = None
    for l in open(asm_path, encoding='utf-8', errors='replace'):
        l = l.rstrip('\n')
        m = re.match(r'^([A-Za-z_][A-Za-z0-9_]*):', l)
        if m:
            cur = m.group(1); funcs.setdefault(cur, [])
        elif cur and l.strip() and not l.strip().startswith(';'):
            funcs[cur].append(l)
            if l.strip() == '返回':
                cur = None
    return funcs.get(fn)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default='qcc_zh_seed.exe')
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(ROOT, a.cc)
    if not os.path.exists(cc):
        print('[环境] 找不到编译器:', cc); return 2
    wd = tempfile.mkdtemp(prefix='qcc_algid_')
    env = dict(os.environ)
    for k in list(env):
        if k.startswith('QCC_'):
            env.pop(k, None)
    env['QCC_RT_PATH'] = os.path.join(ROOT, 'srclib', 'qcc_rt.c')
    bad = []
    try:
        for tag, body, fn, mn, fmt, exp, call in CASES:
            src = os.path.join(wd, tag + '.c')
            open(src, 'w', encoding='ascii').write(HDR + body + 'int main(void){printf("' + fmt + '", ' + call + '); return 0;}\n')
            mm = re.search(r'printf\("([^"]*)"', HDR + body + 'int main(void){printf("' + fmt + '"')
            asm_base = os.path.join(wd, tag)
            r1 = subprocess.run([cc, '-S', src, '-o', asm_base], cwd=ROOT, env=env, capture_output=True, timeout=60)
            exe = os.path.join(wd, tag + '.exe')
            r2 = subprocess.run([cc, src, '-o', exe], cwd=ROOT, env=env, capture_output=True, timeout=60)
            if r1.returncode or r2.returncode:
                bad.append('%s compile rc=%d/%d' % (tag, r1.returncode, r2.returncode)); continue
            fl = func_insns(asm_base + '.asm', fn) or []
            mnc = sum(1 for l in fl if mn in l)
            rr = subprocess.run([exe], capture_output=True, timeout=10)
            got = rr.stdout.decode('utf-8', 'replace').strip()
            ok = (got == exp and mnc == 0 and rr.returncode == 0)
            print('%-9s out=%-8r exp=%-8r f_ins=%2d %s_cnt=%d %s' % (tag, got, exp, len(fl), mn.strip(), mnc, 'OK' if ok else 'FAIL'))
            if not ok:
                bad.append('%s: out=%r mnc=%d' % (tag, got, mnc))
        for tag, body, main_txt, exp, callfn in NEGS:
            src = os.path.join(wd, tag + '.c')
            open(src, 'w', encoding='ascii').write(HDR + body + main_txt)
            exe = os.path.join(wd, tag + '.exe')
            r = subprocess.run([cc, src, '-o', exe], cwd=ROOT, env=env, capture_output=True, timeout=60)
            if r.returncode:
                bad.append('%s compile rc=%d' % (tag, r.returncode)); continue
            rr = subprocess.run([exe], capture_output=True, timeout=10)
            got = rr.stdout.decode('utf-8', 'replace').strip()
            extra = ''
            ok = (got == exp)
            if callfn:
                asm_base = os.path.join(wd, tag)
                subprocess.run([cc, '-S', src, '-o', asm_base], cwd=ROOT, env=env, capture_output=True, timeout=60)
                fl = func_insns(asm_base + '.asm', callfn) or []
                has = any(('调用' in l or 'call' in l.lower()) for l in fl)
                extra = ' call_in_%s=%s' % (callfn, has)
                ok = ok and has
            print('%-11s out=%-20r exp=%-20r %s%s' % (tag, got, exp, 'OK' if ok else 'FAIL', extra))
            if not ok:
                bad.append('%s: out=%r' % (tag, got))
        for tag, src_txt, exp, asm_checks in RUNS:
            src = os.path.join(wd, tag + '.c')
            open(src, 'w', encoding='ascii').write(src_txt)
            exe = os.path.join(wd, tag + '.exe')
            asm_base = os.path.join(wd, tag)
            r1 = subprocess.run([cc, '-S', src, '-o', asm_base], cwd=ROOT, env=env, capture_output=True, timeout=60)
            r2 = subprocess.run([cc, src, '-o', exe], cwd=ROOT, env=env, capture_output=True, timeout=60)
            if r1.returncode or r2.returncode:
                bad.append('%s compile rc=%d/%d' % (tag, r1.returncode, r2.returncode)); continue
            rr = subprocess.run([exe], capture_output=True, timeout=10)
            got = rr.stdout.decode('utf-8', 'replace').strip()
            asm_bad = []
            for fn, mn, want in asm_checks:
                fl = func_insns(asm_base + '.asm', fn) or []
                cnt = sum(1 for l in fl if mn in l)
                if cnt != want:
                    asm_bad.append('%s:%s=%d(exp %d)' % (fn, mn.strip(), cnt, want))
            ok = (got == exp and not asm_bad)
            print('%-13s out=%-38r exp=%-38r %s%s' % (
                tag, got, exp, 'OK' if ok else 'FAIL', (' asm_bad=' + ','.join(asm_bad)) if asm_bad else ''))
            if not ok:
                bad.append('%s: out=%r asm=%s' % (tag, got, asm_bad))
    finally:
        shutil.rmtree(wd, ignore_errors=True)
    print('VERDICT:', 'PASS' if not bad else 'FAIL')
    return 0 if not bad else 1


if __name__ == '__main__':
    sys.exit(main())
