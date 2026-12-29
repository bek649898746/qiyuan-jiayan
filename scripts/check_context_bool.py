#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""check_context_bool.py — S3-3 刀10 判据: 测试上下文不物化布尔 (&& / || / ! / ?:)

断言 (--cc 编译独立 C 探针并运行, 值对照解析模型 / 固定真值):
  1. `if (a && b)` / `if (a || b)` / `while (a && b && i<3)` / `if (!(a < b))` / `if (c ? (a<b) : (a>b))` / 嵌套 `!(a&&b)||c`
     运行输出正确; 且 f 指令数 <= 预算 (直跳 不物化布尔 的回归闸; 数值对固定探针来源稳定);
  2. 值上下文不变: `return a && b;` / `return c ? 7 : 9;` 正确;
  3. 负例: `a && g(1)` a=0 时 g **不被调**; `a || g(0)` a=1 时 g 不被调; `c ? ++n : 100` 只求值选中臂.
退出码: 0 = PASS / 1 = FAIL / 2 = 环境问题
"""
import argparse, os, re, shutil, subprocess, sys, tempfile
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CASES = [
 ('and_test', 'int f(int a,int b){ if (a && b) return 1; return 0; }\n',
  'printf("%d %d %d %d %d %d %d %d %d\\n", f(0,0), f(0,1), f(1,0), f(1,1), f(2,3), f(5,0), f(0,5), f(-1,0), f(0,-1));',
  '0 0 0 1 1 0 0 0 0', 24),
 ('or_test', 'int f(int a,int b){ if (a || b) return 1; return 0; }\n',
  'printf("%d %d %d %d %d %d %d %d\\n", f(0,0), f(0,1), f(1,0), f(1,1), f(2,0), f(0,5), f(-1,0), f(0,-1));',
  '0 1 1 1 1 1 1 1', 25),
 ('not_cmp', 'int f(int a,int b){ if (!(a < b)) return 1; return 0; }\n',
  'printf("%d %d %d %d %d %d\\n", f(1,2), f(2,1), f(2,2), f(-1,0), f(0,-1), f(0,0));',
  '0 1 1 0 1 1', 24),
 ('not_var', 'int f(int a){ if (!a) return 1; return 0; }\n',
  'printf("%d %d %d %d\\n", f(0), f(1), f(-3), f(7));', '1 0 0 0', 19),
 ('tern_test', 'int f(int c,int a,int b){ if (c ? (a < b) : (a > b)) return 1; return 0; }\n',
  'printf("%d %d %d %d %d %d %d %d\\n", f(1,1,0), f(1,0,1), f(0,1,0), f(0,0,1), f(1,5,0), f(0,0,0), f(1,0,0), f(0,7,0));',
  '0 1 1 0 0 0 0 1', 38),
 ('while_and', 'int f(int a,int b){ int i=0; while (a && b && i<3) { i++; } return i; }\n',
  'printf("%d %d %d %d\\n", f(1,1), f(0,1), f(1,0), f(1,1));', '3 0 0 3', 32),
 ('mix_expr', 'int f(int a,int b,int c){ if (!(a && b) || c) return 1; return 0; }\n',
  'int i,j,k,s=0; for(i=0;i<2;i++) for(j=0;j<2;j++) for(k=0;k<2;k++) s = s*2 + f(i,j,k); printf("%d\\n", s);', None, 30),
 ('and_value', 'int f(int a,int b){ return a && b; }\n',
  'printf("%d %d %d %d\\n", f(0,5), f(5,0), f(2,3), f(0,0));', '0 0 1 0', None),
 ('tern_value', 'int f(int c){ return c ? 7 : 9; }\n',
  'printf("%d %d %d\\n", f(1), f(0), f(5));', '7 9 7', None),
]
NEGS = [
 ('neg_and_call', 'static int calls; int g(int x){calls++; return x;}\nint f(int a){ if (a && g(1)) return 1; return 0; }\n', '0 0 1 1', None),
 ('neg_or_call', 'static int calls; int g(int x){calls++; return x;}\nint f(int a){ if (a || g(0)) return 1; return 0; }\n', '1 0 0 1', None),
 ('tern_side', '', '1 2 2', 'int main(void){ int n=0; int x = (1 ? ++n : 100); int y = (0 ? 100 : ++n); printf("%d %d %d\\n", x, y, n); return 0; }'),
]

def func_insns(asm_path, fn):
    if not os.path.exists(asm_path): return []
    out = []; on = False
    for l in open(asm_path, encoding='utf-8', errors='replace'):
        l = l.rstrip('\n')
        if l.startswith(fn + ':'): on = True; continue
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
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(ROOT, a.cc)
    if not os.path.exists(cc): print('[环境] 缺:', cc); return 2
    wd = tempfile.mkdtemp(prefix='qcc_ctxbool_')
    env = dict(os.environ)
    for k in list(env):
        if k.startswith('QCC_'): env.pop(k, None)
    env['QCC_RT_PATH'] = os.path.join(ROOT, 'srclib', 'qcc_rt.c')
    bad = []
    # python model for mix_expr
    s_exp = 0
    for i in range(2):
        for j in range(2):
            for k in range(2):
                s_exp = s_exp * 2 + (1 if ((not (i and j)) or k) else 0)
    try:
        for tag, body, main_body, exp, limit in CASES:
            if exp is None: exp = str(s_exp)
            src = os.path.join(wd, tag + '.c')
            open(src, 'w', encoding='ascii', newline='\n').write('#include <stdio.h>\n' + body + 'int main(void){ ' + main_body + ' return 0; }\n')
            exe = os.path.join(wd, tag + '.exe')
            r = subprocess.run([cc, src, '-o', exe], cwd=ROOT, env=env, capture_output=True, timeout=60)
            if r.returncode:
                print(tag, 'COMPILE FAIL', ((r.stdout + r.stderr).decode('utf-8', 'replace'))[:160]); bad.append(tag); continue
            rr = subprocess.run([exe], capture_output=True, timeout=10)
            got = rr.stdout.decode('utf-8', 'replace').strip()
            ok = (got == exp)
            extra = ''
            if limit is not None:
                ab = os.path.join(wd, tag)
                subprocess.run([cc, '-S', src, '-o', ab], cwd=ROOT, env=env, capture_output=True, timeout=60)
                ni = len(func_insns(ab + '.asm', 'f'))
                extra = ' f_ins=%d<=%d' % (ni, limit)
                ok = ok and (ni <= limit)
            print('%-11s out=%-24r exp=%-24r %s%s' % (tag, got, exp, 'OK' if ok else 'FAIL', extra))
            if not ok: bad.append(tag)
        for tag, body, exp, main_override in NEGS:
            src = os.path.join(wd, tag + '.c')
            if main_override:
                txt = '#include <stdio.h>\n' + main_override + '\n'
            else:
                txt = '#include <stdio.h>\n' + body + 'int main(void){ int r0=f(0); int c0=calls; int r1=f(1); int c1=calls; printf("%d %d %d %d\\n", r0, c0, r1, c1); return 0; }\n'
                if tag == 'neg_or_call':
                    txt = '#include <stdio.h>\n' + body + 'int main(void){ int a0=1; int r0=f(a0); int c0=calls; int r1=f(0); int c1=calls; printf("%d %d %d %d\\n", r0, c0, r1, c1); return 0; }\n'
            open(src, 'w', encoding='ascii', newline='\n').write(txt)
            exe = os.path.join(wd, tag + '.exe')
            r = subprocess.run([cc, src, '-o', exe], cwd=ROOT, env=env, capture_output=True, timeout=60)
            if r.returncode:
                print(tag, 'COMPILE FAIL', ((r.stdout + r.stderr).decode('utf-8', 'replace'))[:160]); bad.append(tag); continue
            rr = subprocess.run([exe], capture_output=True, timeout=10)
            got = rr.stdout.decode('utf-8', 'replace').strip()
            ok = (got == exp)
            print('%-11s out=%-24r exp=%-24r %s' % (tag, got, exp, 'OK' if ok else 'FAIL'))
            if not ok: bad.append(tag)
    finally:
        shutil.rmtree(wd, ignore_errors=True)
    print('VERDICT:', 'PASS' if not bad else 'FAIL', bad)
    return 0 if not bad else 1

if __name__ == '__main__':
    sys.exit(main())
