#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""check_mid_call_abi —— P2-A M5b 判据：多参 Win64 ABI 直传（2..4 叶实参 不压栈；-O2；2026-12-29 · 虾米）。

口径（施工表 v2 · P2-A M5b 首切片）：
  * 现状：用户函数调用 实参全部 push → 从栈读回 rcx/rdx/r8/r9（被调已按 Win64 寄存器读参）。
  * 切片：-O2 下、Win64（非 ELF -c）、2..4 个 实参全为「简单叶」（int 常量 / 局部 int 变量，非浮/非长/非 static/非数组/非指针）、
    非 sret/非函数指/非变参(printf 等)/非 浮点函数/上亥==0/本函VLA==0/参压深==0/生成栈深==0、被调形参非长非浮
    → 实参 直接 求值进 rcx/rdx/r8/r9（不 push、不减栈、不读回、不加栈；`调形` bit3 记直传多，IR 回放 `抽调` 同口径重放）。
  * 门控：优化级>=2（-O1/-O0 不动）；其它形态 保持 原 压栈路径 fail-closed。
探针：
  * SRC_MAIN：add2(a,b) / add2(10,20) / mul3(a,b,2) / mix4(9,2,3,5) → 输出 == gcc；-O2 != -O1。
  * SRC_PUSH：main 只做 3 个 直传调用 → -O2 -c 的 main 段 push 计数 == 2（仅序言 push rbp/rbx）；-O1 -c 的 main 段 push 计数 > 2（-O1 不动）。
  * SRC_PTR：函数指针调用 2 参 → 输出 == gcc（未直传也正确）。
  * SRC_NEG：非叶实参(a+1 / g(x) 调用) / 6 参(>4) / 浮点调用 / 结构体返回 → 输出 == gcc。
断言：
  1. SRC_MAIN O0/O1/O2 输出+rc == gcc；-O2 产物 != -O1 产物；-O2 -c != -O1 -c；
  2. SRC_PUSH O2 运行 rc == gcc（值）；objdump main 段 push 计数 -O2 == 2 且 -O1 > 2；
  3. SRC_PTR / SRC_NEG 的 O0/O1/O2 输出+rc == gcc。
退出码: 0 = PASS / 1 = RED
"""
import argparse
import os
import re
import subprocess
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, 'scripts'))
from qcc_codegen import ENV_VAR as _QCGEN  # noqa: E402
from qcc_tmp import tmp_dir  # noqa: E402
RT = os.path.join(REPO, 'srclib', 'qcc_rt.c')

SRC_MAIN = r'''#include <stdio.h>
int add2(int a, int b) { return a + b; }
int mul3(int a, int b, int c) { return (a + b) * c; }
int mix4(int a, int b, int c, int d) { return a - b + c * d; }
int main(void) {
    int a = 3, b = 4, r;
    r = add2(a, b); printf("%d ", r);
    r = add2(10, 20); printf("%d ", r);
    r = mul3(a, b, 2); printf("%d ", r);
    r = mix4(9, 2, 3, 5); printf("%d\n", r);
    return 0;
}
'''

SRC_PUSH = r'''int add2(int a, int b) { return a + b; }
int mul3(int a, int b, int c) { return (a + b) * c; }
int main(void) {
    int a = 3, b = 4, r;
    r = add2(a, b);
    r = r + add2(10, 20);
    r = r + mul3(a, b, 2);
    return r;
}
'''

SRC_PTR = r'''#include <stdio.h>
int add2(int a, int b) { return a + b; }
int main(void) {
    int (*fp)(int, int) = add2;
    int a = 5, b = 6, r;
    r = fp(a, b);
    printf("%d\n", r);
    return 0;
}
'''

SRC_NEG = r'''#include <stdio.h>
int add2(int a, int b) { return a + b; }
int g(int x) { return x * 2; }
int sum6(int a, int b, int c, int d, int e, int f) { return a + b + c + d + e + f; }
double fsum(double a, double b) { return a + b; }
struct P { int x; int y; };
struct P mkp(int x, int y) { struct P p; p.x = x; p.y = y; return p; }
int main(void) {
    int a = 3, b = 4, r;
    r = add2(a + 1, b); printf("%d ", r);
    r = sum6(1, 2, 3, 4, 5, 6); printf("%d ", r);
    printf("%d ", add2(g(2), g(3)));
    printf("%.1f ", fsum(1.5, 2.5));
    { struct P p = mkp(a, b); printf("%d %d\n", p.x, p.y); }
    return 0;
}
'''


def clean_env():
    e = dict(os.environ)
    for k in list(e):
        if k in (_QCGEN,) or k.startswith('QCC_DBG') or k in ('QCC_DUMP', 'QCC_MID_OFF', 'QCC_IR_STATS'):
            e.pop(k, None)
    e['QCC_RT_PATH'] = RT
    return e


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(REPO, 'qcc_zh_seed.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(REPO, a.cc)
    if not os.path.exists(cc):
        print('[SKIP] 缺编译器: %s' % cc)
        return 2
    w = tmp_dir('qcc_m5b')
    env = clean_env()
    bad = []

    def gcc_build(code, tag):
        sp = os.path.join(w, 'g_%s.c' % tag)
        open(sp, 'w', encoding='ascii', newline='\n').write(code)
        g = os.path.join(w, 'g_%s.exe' % tag)
        gr = subprocess.run(['gcc', '-O0', '-w', sp, '-o', g], capture_output=True, timeout=120)
        if gr.returncode != 0:
            return None, None
        rt = subprocess.run([g], capture_output=True, timeout=30)
        out = (rt.stdout or b'').decode('utf-8', 'replace').strip().replace('\r', '')
        return (rt.returncode, out), g

    def build_run(code, tag, flags):
        sp = os.path.join(w, 'in_%s.c' % tag)
        if not os.path.exists(sp):
            open(sp, 'w', encoding='ascii', newline='\n').write(code)
        exe = os.path.join(w, 'in_%s_%s.exe' % (tag, '_'.join(f.strip('-') for f in flags)))
        rr = subprocess.run([cc] + flags + [sp, '-o', exe], capture_output=True, env=env, timeout=120)
        txt = ((rr.stdout or b'') + (rr.stderr or b'')).decode('utf-8', 'replace')
        if rr.returncode != 0 or not os.path.exists(exe):
            return None, 'compile rc=%d %s' % (rr.returncode, txt[-160:])
        rt = subprocess.run([exe], capture_output=True, timeout=30)
        out = (rt.stdout or b'').decode('utf-8', 'replace').strip().replace('\r', '')
        return (rt.returncode, out), None

    def push_count_main(o, tag):
        try:
            d = subprocess.run(['objdump', '-d', o], capture_output=True, timeout=60)
        except Exception as ex:
            return None, 'objdump 不可用: %s' % ex
        t = (d.stdout or b'').decode('utf-8', 'replace')
        i = t.find('<main>:')
        if i < 0:
            return None, 'objdump 无 <main>'
        j = t.find('\n\n', i)
        seg = t[i:j if j > 0 else len(t)]
        n = len(re.findall(r'\bpush\b', seg))
        return n, None

    # 1. SRC_MAIN
    g_expect, _ = gcc_build(SRC_MAIN, 'main')
    if g_expect is None:
        bad.append('SRC_MAIN gcc 失败'); g_expect = (0, '7 30 14 22')
    for fl in (['-O0'], ['-O1'], ['-O2']):
        res, err = build_run(SRC_MAIN, 'main', fl)
        if err:
            bad.append('SRC_MAIN %s %s' % (' '.join(fl), err)); continue
        if res != g_expect:
            bad.append('SRC_MAIN %s 输出/rc != gcc: %r vs %r' % (' '.join(fl), res, g_expect))
    # -O2 != -O1 (产物) ; -c 差
    sp = os.path.join(w, 'in_main.c')
    e2 = os.path.join(w, 'm_o2.exe'); e1 = os.path.join(w, 'm_o1.exe')
    r2 = subprocess.run([cc, '-O2', sp, '-o', e2], capture_output=True, env=env, timeout=120)
    r1 = subprocess.run([cc, '-O1', sp, '-o', e1], capture_output=True, env=env, timeout=120)
    if r2.returncode == 0 and r1.returncode == 0:
        if open(e2, 'rb').read() == open(e1, 'rb').read():
            bad.append('SRC_MAIN -O2 产物 == -O1 产物（期望有差）')
    else:
        bad.append('SRC_MAIN -O2/-O1 编译失败 rc=%d/%d' % (r2.returncode, r1.returncode))
    c2 = os.path.join(w, 'main_o2.o'); c1 = os.path.join(w, 'main_o1.o')
    q2 = subprocess.run([cc, '-c', '-O2', sp, '-o', c2], capture_output=True, env=env, timeout=120)
    q1 = subprocess.run([cc, '-c', '-O1', sp, '-o', c1], capture_output=True, env=env, timeout=120)
    if q2.returncode == 0 and q1.returncode == 0:
        if open(c2, 'rb').read() == open(c1, 'rb').read():
            bad.append('-O2 -c == -O1 -c（期望有差）')
    else:
        bad.append('-c 编译失败 rc=%d/%d' % (q2.returncode, q1.returncode))

    # 2. SRC_PUSH: push 计数
    g_push, _ = gcc_build(SRC_PUSH, 'push')
    for fl in (['-O2'],):
        res, err = build_run(SRC_PUSH, 'push', fl)
        if err:
            bad.append('SRC_PUSH %s %s' % (' '.join(fl), err))
        elif g_push is not None and res != g_push:
            bad.append('SRC_PUSH O2 rc/out != gcc: %r vs %r' % (res, g_push))
    spush = os.path.join(w, 'in_push.c')
    po2 = os.path.join(w, 'push_o2.o'); po1 = os.path.join(w, 'push_o1.o')
    t2 = subprocess.run([cc, '-c', '-O2', spush, '-o', po2], capture_output=True, env=env, timeout=120)
    t1 = subprocess.run([cc, '-c', '-O1', spush, '-o', po1], capture_output=True, env=env, timeout=120)
    n2 = n1 = None
    if t2.returncode == 0:
        n2, e2 = push_count_main(po2, 'o2')
        if e2:
            bad.append('SRC_PUSH O2 push计数: ' + e2)
        elif n2 != 2:
            bad.append('SRC_PUSH -O2 main 段 push 计数 = %d (期望 2 = 仅序言 push rbp/rbx)' % n2)
    else:
        bad.append('SRC_PUSH -O2 -c 失败 rc=%d' % t2.returncode)
    if t1.returncode == 0:
        n1, e1 = push_count_main(po1, 'o1')
        if e1:
            bad.append('SRC_PUSH O1 push计数: ' + e1)
        elif n1 is not None and n1 <= 2:
            bad.append('SRC_PUSH -O1 main 段 push 计数 = %d (期望 >2 — -O1 不动, 仍压栈)' % n1)
    else:
        bad.append('SRC_PUSH -O1 -c 失败 rc=%d' % t1.returncode)

    # 2b. argpass 开关回退 (--no-mid-argpass / --no-mid-all / QCC_MID_OFF=argpass → 回到 -O1 push 计数)
    for tag2, fl2, ev2 in (('noarg', ['-O2', '--no-mid-argpass'], None), ('noall', ['-O2', '--no-mid-all'], None), ('offenv', ['-O2'], {'QCC_MID_OFF': 'argpass'})):
        oo = os.path.join(w, 'push_%s.o' % tag2)
        e2 = dict(env)
        if ev2:
            e2.update(ev2)
        tt = subprocess.run([cc, '-c'] + fl2 + [spush, '-o', oo], capture_output=True, env=e2, timeout=120)
        if tt.returncode != 0:
            bad.append('SRC_PUSH %s -c 失败 rc=%d' % (tag2, tt.returncode)); continue
        nn, ee = push_count_main(oo, tag2)
        if ee:
            bad.append('SRC_PUSH %s: %s' % (tag2, ee))
        elif n1 is not None and nn != n1:
            bad.append('SRC_PUSH %s push 计数=%s (期望 == -O1: %s)' % (tag2, nn, n1))
    # 3. SRC_PTR / SRC_NEG
    for tag, code in (('ptr', SRC_PTR), ('neg', SRC_NEG)):
        gx, _ = gcc_build(code, tag)
        if gx is None:
            bad.append('%s gcc 失败' % tag); continue
        for fl in (['-O0'], ['-O1'], ['-O2']):
            res, err = build_run(code, tag, fl)
            if err:
                bad.append('%s %s %s' % (tag, ' '.join(fl), err)); continue
            if res != gx:
                bad.append('%s %s 输出/rc != gcc: %r vs %r' % (tag, ' '.join(fl), res, gx))

    print('[m5b] push计数 -O2=%s -O1=%s' % (n2, n1))
    if bad:
        print('== P2-A M5b 多参 Win64 ABI 直传 判据: FAIL ==')
        for b in bad:
            print('  - ' + b)
        return 1
    print('== P2-A M5b 多参 Win64 ABI 直传 判据: PASS ==')
    return 0


if __name__ == '__main__':
    sys.exit(main())
