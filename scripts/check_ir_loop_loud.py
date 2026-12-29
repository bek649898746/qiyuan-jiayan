#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""check_ir_loop_loud.py —— G4 / B-1：IR 后端「未实现形态嘹亮失败 · 禁 rc=0 运行崩/静默错」闸。

判据（对每个探针在 `qcc_codegen.ENV_VAR=ir` 下只允许两种结局）：
  ① 嘹亮拒收：rc != 0，且 stderr 含 `[ERR] IR-BACKEND-UNIMPL` 或明确错误码 `[ERR] A<digits>`，
     stdout 不得出现 `OK:`，且**不落产物**；
  ② 成功：rc == 0，产物存在；运行 rc == 0 且 stdout 与 gcc -O0 参考逐字符相同（换行归一化）。
  任何「rc == 0 但无产物 / 运行崩 / 输出异于 gcc」= FAIL（静默错产物/假绿）。

另含两项负例：
  - 语法/语义必错输入 `int x = ;`（A1004）在 IR 模式下必须嘹亮拒收且无产物（负例通道可达）；
  - **静态契约**：主源里每个 `IR-BACKEND-UNIMPL` 报错点之后必须紧跟 `退出(1)`/`终止程序()`，
    证明「未实现形态一旦命中必以非零退出、不落产物」，不是只打印一句就继续出码。

用法: python -X utf8 scripts/check_ir_loop_loud.py [--cc qcc_zh_seed.exe]
退出码: 0 = PASS / 1 = FAIL / 2 = 环境未就绪
"""
import argparse
import hashlib
import os
import re
import shutil
import subprocess
import sys
from qcc_codegen import ENV_VAR as _QCGEN

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'srclib_jiayan', 'qcc_zh.jy')

# 代表形态探针：覆盖历史最容易「未实现却 rc=0 落错产物 / 运行崩」的族
PROBES = [
    ('ctl', '#include <stdio.h>\nint main(void){ int i,s=0; for(i=0;i<6;i++){ if(i&1) s+=i; else s-=i; } printf("%d\\n", s); return 0; }\n'),
    ('fptr', 'typedef int (*F)(int);\nstatic int op0(int x){return x+3;} static int op1(int x){return x*5;}\nstatic F tab[2]={op0,op1};\nint main(void){ int t = tab[1](3); int u = op0(4); return (t - 15) + (u - 7); }\n'),
    ('struct', 'struct S { int a; short b; char c; };\nstruct S mk(int x){ struct S s; s.a=x; s.b=2; s.c=3; return s; }\nint main(void){ struct S s = mk(4); return (s.a + s.b + s.c) - 9; }\n'),
    ('long64', '#include <stdio.h>\nint main(void){ unsigned int u=0x80000000u; long long a=(long long)(int)(u+0u); printf("%lld\\n", a); return 0; }\n'),
    ('bitfield', 'struct B { unsigned a:1; unsigned b:3; unsigned c:4; };\nint main(void){ struct B b; b.a=1; b.b=5; b.c=9; return (b.a+b.b+b.c)-15; }\n'),
    ('varargs', '#include <stdarg.h>\nint sum(int n, ...){ va_list ap; va_start(ap,n); int i,s=0; for(i=0;i<n;i++) s+=va_arg(ap,int); va_end(ap); return s; }\nint main(void){ return sum(3,1,2,3)-6; }\n'),
    ('switch', 'int main(void){ int s=0; switch(2){case 1:s+=1; case 2:s+=2; case 3:s+=4; break; default:s+=8;} return s-6; }\n'),
    ('vla', 'int f(int n){ int a[n]; int i; for(i=0;i<n;i++) a[i]=i; return a[n-1]; }\nint main(void){ return f(4)-3; }\n'),
    ('float', '#include <stdio.h>\nint main(void){ double a=1.25,b=2.5; printf("%.2f\\n", a*b); return (int)(a*b)-3; }\n'),
    ('ptrarr', 'int main(void){ int a[3][4]; int i,j,s=0; for(i=0;i<3;i++) for(j=0;j<4;j++) a[i][j]=i*4+j; for(i=0;i<3;i++) s+=a[i][3]; return s-21; }\n'),
    ('static', 'static int g[4]={1,2,3,4}; static int n;\nint bump(void){ return g[n++ & 3]; }\nint main(void){ return bump()+bump()+bump()-6; }\n'),
    ('incarg', '#include <stdio.h>\nstatic int a[4]={10,20,30,40}; static int n;\nint main(void){ int x=a[n++]; printf("%d %d\\n", x, n); return 0; }\n'),
]

NEG_CASES = [
    ('miss_init_file', 'int x = ;\n', 'A1004'),
    ('undef_ident', 'int main(void){ return qzx_undef_loud; }\n', 'A1001'),
]


def dec(b):
    return (b or b'').decode('utf-8', 'replace')


def norm(s):
    return s.replace('\r\n', '\n').replace('\r', '\n')


def run(cmd, cwd, env, timeout=120):
    try:
        r = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, timeout=timeout)
        return r.returncode, dec(r.stdout), dec(r.stderr)
    except subprocess.TimeoutExpired:
        return -9, '', 'TIMEOUT'


def static_contract():
    """静态契约：每个 IR-BACKEND-UNIMPL 报错点必须紧跟 退出(1)/终止程序()。"""
    src = open(SRC, encoding='utf-8').read()
    lines = src.splitlines()
    bad = []
    sites = 0
    for i, l in enumerate(lines):
        if 'IR-BACKEND-UNIMPL' not in l or l.strip().startswith('/*') or l.strip().startswith('*') or '⚠️' in l:
            continue
        # 只认真正 输出到文件(错误流, "[ERR] IR-BACKEND-UNIMPL... 的代码行
        if '输出到文件(错误流' not in l:
            continue
        sites += 1
        seg = '\n'.join(lines[i:i + 16])
        if ('退出(1)' not in seg) and ('终止程序()' not in seg):
            bad.append(i + 1)
    return sites, bad


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(ROOT, 'qcc_zh_seed.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(ROOT, a.cc)
    if not os.path.exists(cc):
        print('[SKIP] 编译器不存在:', cc)
        return 2
    rt = os.path.join(ROOT, 'srclib', 'qcc_rt.c')
    bad = []
    tmp = __import__('tempfile').mkdtemp(prefix='qcc_loop_loud_')
    try:
        env_lg = {k: v for k, v in os.environ.items() if k != _QCGEN}
        env_lg['QCC_RT_PATH'] = rt
        env_ir = dict(env_lg)
        env_ir[_QCGEN] = 'ir'
        have_gcc = shutil.which('gcc') is not None

        # ---- ①/② 探针矩阵（IR 下：嘹亮拒收 或 正确成功） ----
        refused = 0
        passed = 0
        for name, code in PROBES:
            sp = os.path.join(tmp, name + '.c')
            open(sp, 'w', encoding='ascii', newline='\n').write(code)
            # gcc 参考输出/rc（可选）
            g_out, g_rc = None, None
            if have_gcc:
                ge = os.path.join(tmp, name + '.gcc.exe')
                rc, so, se = run(['gcc', '-O0', '-w', '-o', ge, sp], tmp, env_lg)
                if rc == 0 and os.path.exists(ge):
                    grc, gso, gse = run([ge], tmp, env_lg)
                    g_out, g_rc = norm(gso), grc
            outp = os.path.join(tmp, name + '.ir.exe')
            rc, so, se = run([cc, sp, '-o', outp], ROOT, env_ir)
            if rc != 0:
                explicit = ('IR-BACKEND-UNIMPL' in se) or (re.search(r'\[ERR\]\s*A\d+', se) is not None)
                ok = explicit and ('OK:' not in so) and (not os.path.exists(outp))
                print('[%s] %-10s loud-refuse rc=%d explicit=%s OK=%s art=%s' % (
                    'PASS' if ok else 'FAIL', name, rc, explicit, 'OK:' in so, os.path.exists(outp)))
                if not ok:
                    bad.append(name)
                refused += 1
                continue
            # rc == 0: 必须产物存在 + 运行正确 + 与 gcc 相同
            art = os.path.exists(outp)
            if not art:
                print('[FAIL] %-10s rc=0 但无产物' % name)
                bad.append(name)
                continue
            rrc, rso, rse = run([outp], tmp, env_lg)
            ok = (rrc == 0)
            if ok and have_gcc and g_rc is not None:
                ok = (rrc == g_rc) and (norm(rso) == g_out)
            print('[%s] %-10s success run_rc=%s gcc_rc=%s out_eq=%s' % (
                'PASS' if ok else 'FAIL', name, rrc, g_rc,
                (norm(rso) == g_out) if (have_gcc and g_out is not None) else 'n/a'))
            if not ok:
                bad.append(name)
                print('        ir stderr:', se.strip()[:200])
            else:
                passed += 1

        # ---- ③ 负例：明确错误码 + 无 OK + 无产物 ----
        for name, code, want in NEG_CASES:
            sp = os.path.join(tmp, name + '.c')
            open(sp, 'w', encoding='ascii', newline='\n').write(code)
            outp = os.path.join(tmp, name + '.ir.exe')
            rc, so, se = run([cc, sp, '-o', outp], ROOT, env_ir)
            ok = (rc != 0) and (want in se) and ('OK:' not in so) and (not os.path.exists(outp))
            print('[%s] neg %-14s rc=%d want=%s art=%s' % (
                'PASS' if ok else 'FAIL', name, rc, want, os.path.exists(outp)))
            if not ok:
                bad.append('neg:' + name)

        # ---- ④ 静态契约：UNIMPL 报错点必以非零终止 ----
        sites, noexit = static_contract()
        okc = (sites > 0) and (not noexit)
        print('[%s] static UNIMPL sites=%d 缺非零退出=%s' % (
            'PASS' if okc else 'FAIL', sites, noexit))
        if not okc:
            bad.append('static-unimpl-exit')

        print('=' * 70)
        print('== IR loop-loud: %s (probes pass=%d refused_loud=%d/%d, neg=%d, static_sites=%d%s) ==' % (
            'PASS' if not bad else 'FAIL', passed, refused, len(PROBES), len(NEG_CASES), sites,
            '' if not bad else ', bad=' + ','.join(bad)))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return 0 if not bad else 1


if __name__ == '__main__':
    sys.exit(main())
