#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""check_mid_devirt_wide —— 1b-1/2 calls devirt 补完判据（2026-12-30 虾米 · 批次 1）。

范围（位 2048 devirt + 位 256 inline 复用；`--no-mid-devirt` / `--no-mid-inline` / `QCC_MID_OFF=devirt` / `--no-mid-all` 关）：
  W1 轻索引闭包：`t[(i+1)&3](s)`（旧 首切片=0 命中 → 补完 命中）：devirt 命中 >0；
     `--no-mid-inline` 下 main 段 `call op0..3` 计数 == 4（每臂直调）；语义 == gcc。
  W2 嵌套条件表达式 索引：`t[i==0 ? 1 : (i==1 ? 2 : 3)](s)` + 3 参 版本（验 索引求值 不 clobber rcx/rdx/r8）；
     命中 >0 且 语义 == gcc（多参 运行对照 抓 r1/r2 破坏）。
  W3 更多元（≤8）：8 元 表 `t8[i&7](s)` 命中且 `--no-mid-inline` main 段 call op0..7 == 8。
  W4 每臂 leaf 内联：calls 形（4 静态 leaf 单表式）默认 -O2：`inline=` 命中 >0、main 段 `call op0..3` == 0、
     语义 == gcc；`--no-mid-inline` 下 inline 命中 == 0 且 call op 计数 == 4（回退=直调 臂）；
     默认 -O2 产物 != `--no-mid-inline` 产物（确有内联字节差）。
  W5 非轻索引 仍拒：`t[(i*4)&3](s)`（乘→写 r1）与 `t[i%4](s)`（除/余→写 r1/r2）→ devirt 命中 == 0，
     且 O2 产物 == O2 `--no-mid-devirt` 产物（不命中）。
  W6 开关/红线：`--no-mid-devirt` 与 `QCC_MID_OFF=devirt` 产物相同、devirt 命中 0；`-O2 --no-mid-all` == `-O1` 字节。

用法: python -X utf8 scripts/check_mid_devirt_wide.py [--cc qcc_zh_seed.exe]
退出码: 0 = PASS / 1 = RED / 2 = 环境缺
"""
import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RT = os.path.join(REPO, 'srclib', 'qcc_rt.c')

HDR = r'''#include <stdio.h>
typedef int (*fn_t)(int);
static int op0(int x) { return x + 3; }
static int op1(int x) { return x * 5 + 1; }
static int op2(int x) { return (x ^ 17) - 2; }
static int op3(int x) { return x - 7; }
static int op4(int x) { return x + 11; }
static int op5(int x) { return x - 3; }
static int op6(int x) { return x * 3; }
static int op7(int x) { return x ^ 1; }
'''

P_LIGHT = HDR + r'''static fn_t t[4] = { op0, op1, op2, op3 };
int main(void) { int i, s = 1; for (i = 0; i < 1000; i++) { int v = t[i & 3](s); s = (v + (i & 255)) & 0xffff; } printf("%d\n", s); return 0; }
'''
P_ADD = HDR + r'''static fn_t t[4] = { op0, op1, op2, op3 };
int main(void) { int i, s = 1; for (i = 0; i < 1000; i++) { int v = t[(i + 1) & 3](s); s = (v + (i & 255)) & 0xffff; } printf("%d\n", s); return 0; }
'''
P_ADD3 = HDR + r'''typedef int (*fn3_t)(int, int, int);
static int q0(int a, int b, int c) { return a + b + c; }
static int q1(int a, int b, int c) { return a * 3 + b - c; }
static int q2(int a, int b, int c) { return (a ^ b) + c * 5; }
static int q3(int a, int b, int c) { return a - b + c * 7; }
static fn3_t t[4] = { q0, q1, q2, q3 };
int main(void) { int i, s = 1; for (i = 0; i < 1000; i++) { int v = t[(i + 1) & 3](s, i, s + 1); s = (v + (i & 255)) & 0xffff; } printf("%d\n", s); return 0; }
'''
P_TERN = HDR + r'''static fn_t t[4] = { op0, op1, op2, op3 };
int main(void) { int i, s = 1; for (i = 0; i < 1000; i++) { int v = t[i == 0 ? 1 : (i == 1 ? 2 : 3)](s); s = (v + (i & 255)) & 0xffff; } printf("%d\n", s); return 0; }
'''
P_TERN3 = HDR + r'''typedef int (*fn3_t)(int, int, int);
static int q5(int a, int b, int c) { return a + b * 3 + c; }
static int q6(int a, int b, int c) { return a * 5 - b + c; }
static int q7(int a, int b, int c) { return (a ^ c) + b * 7; }
static fn3_t t[4] = { q5, q6, q7, q5 };
int main(void) { int i, s = 1; for (i = 0; i < 1000; i++) { int v = t[i < 0 ? 0 : (i < 500 ? 2 : 1)](s, i, s + 3); s = (v + (i & 255)) & 0xfff; } printf("%d\n", s); return 0; }
'''
P_EIGHT = HDR + r'''static fn_t t8[8] = { op0, op1, op2, op3, op4, op5, op6, op7 };
int main(void) { int i, s = 1; for (i = 0; i < 1000; i++) { int v = t8[i & 7](s); s = (v + (i & 255)) & 0xffff; } printf("%d\n", s); return 0; }
'''
P_NEGIL = HDR + r'''static fn_t t[4] = { op0, op1, op2, op3 };
int main(void) { int i, s = 1; for (i = 0; i < 1000; i++) { int v = t[(i * 4) & 3](s); s = (v + (i & 255)) & 0xffff; } printf("%d\n", s); return 0; }
'''
P_NEGMOD = HDR + r'''static fn_t t[4] = { op0, op1, op2, op3 };
int main(void) { int i, s = 1; for (i = 0; i < 1000; i++) { int v = t[i % 4](s); s = (v + (i & 255)) & 0xffff; } printf("%d\n", s); return 0; }
'''


def clean_env():
    e = dict(os.environ)
    e['QCC_RT_PATH'] = RT
    for k in list(e):
        if k.startswith('QCC_DBG') or k in ('QCC_CODEGEN', 'QCC_DUMP', 'QCC_MID_OFF', 'QCC_IR_STATS'):
            e.pop(k, None)
    return e


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(REPO, 'qcc_zh_seed.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(REPO, a.cc)
    if not os.path.exists(cc):
        print('[环境] 找不到编译器: %s' % cc)
        return 2
    w = tempfile.mkdtemp(prefix='qcc_dvw_')
    env = clean_env()
    bad = []
    info = []

    def gcc_out(code, tag):
        sp = os.path.join(w, 'g_%s.c' % tag)
        open(sp, 'w', encoding='ascii', newline='\n').write(code)
        g = os.path.join(w, 'g_%s.exe' % tag)
        r = subprocess.run(['gcc', '-O0', '-w', sp, '-o', g], capture_output=True, timeout=120)
        if r.returncode != 0:
            return None
        x = subprocess.run([g], capture_output=True, timeout=60)
        return (x.returncode, (x.stdout or b'').decode('utf-8', 'replace').strip().replace('\r', ''))

    def build_o(code, tag, flags, env2=None):
        sp = os.path.join(w, tag + '.c')
        open(sp, 'w', encoding='ascii', newline='\n').write(code)
        o = os.path.join(w, tag + '.o')
        e = dict(env)
        if env2:
            e.update(env2)
        r = subprocess.run([cc, '-c'] + flags + [sp, '-o', o], capture_output=True, env=e, timeout=120)
        txt = ((r.stdout or b'') + (r.stderr or b'')).decode('utf-8', 'replace')
        return o if (r.returncode == 0 and os.path.exists(o)) else None, txt

    def build_run(code, tag, flags, env2=None):
        sp = os.path.join(w, tag + '.c')
        open(sp, 'w', encoding='ascii', newline='\n').write(code)
        exe = os.path.join(w, tag + '.exe')
        e = dict(env)
        if env2:
            e.update(env2)
        r = subprocess.run([cc] + flags + [sp, '-o', exe], capture_output=True, env=e, timeout=120)
        if r.returncode != 0 or not os.path.exists(exe):
            return None, None, ((r.stdout or b'') + (r.stderr or b'')).decode('utf-8', 'replace')[-200:]
        x = subprocess.run([exe], capture_output=True, timeout=60)
        return exe, (x.returncode, (x.stdout or b'').decode('utf-8', 'replace').strip().replace('\r', '')), None

    def parse(txt):
        dv = None
        il = None
        m = re.search(r'\[IR-STATS\]\s+mid\s+.*?\bdevirt=(\d+)/(\d+)', txt)
        if m:
            dv = int(m.group(1))
        m = re.search(r'\[IR-STATS\]\s+mid\s+.*?\binline=(\d+)/(\d+)', txt)
        if m:
            il = int(m.group(1))
        return dv, il

    def op_calls(o):
        t = subprocess.run(['objdump', '-dr', o], capture_output=True).stdout.decode('utf-8', 'replace')
        i = t.find('<main>')
        if i < 0:
            return None, None
        j = t.find('\n\n', i)
        seg = t[i:j if j > 0 else len(t)].splitlines()
        n = 0
        for k, l in enumerate(seg):
            if re.search(r'\bcall\b', l):
                if re.search(r'<(op|q)[0-9]+>', l):
                    n += 1
                    continue
                if k + 1 < len(seg) and re.search(r'REL32\s+(op|q)[0-9]+\b', seg[k + 1]):
                    n += 1
        nind = sum(1 for l in seg if re.search(r'call\s+(QWORD PTR )?\*?r10\b', l))
        return n, nind

    def rd(p):
        return open(p, 'rb').read() if p and os.path.exists(p) else None

    e_mid = dict(env); e_mid['QCC_IR_STATS'] = '1'

    # --- W1 轻索引 (i+1)&3 + 3 参（r1/r2 保护）---
    for tag, code in (('w_add', P_ADD), ('w_add3', P_ADD3)):
        exe, res, err = build_run(code, tag, ['-O2'])
        g = gcc_out(code, tag)
        if err:
            bad.append('W1 %s 编译失败: %s' % (tag, err))
        elif res != g:
            bad.append('W1 %s -O2 运行 != gcc: %r vs %r' % (tag, res, g))
        o2, txt = build_o(code, tag + '_o2', ['-O2'], e_mid)
        oi, txti = build_o(code, tag + '_noi', ['-O2', '--no-mid-inline'])
        dv, _ = parse(txt)
        info.append('W1 %-6s devirt=%s' % (tag, dv))
        if dv is None or dv <= 0:
            bad.append('W1 %s devirt 命中=%s (期望 >0；非轻索引 补完)' % (tag, dv))
        if o2 and oi:
            n2, _ = op_calls(o2)
            ni, _ = op_calls(oi)
            if ni != 4:
                bad.append('W1 %s --no-mid-inline main call op 计数=%s (期望 4 = 每臂直调)' % (tag, ni))
            if tag == 'w_add' and n2 != 0:
                bad.append('W1 %s 默认 -O2 main call op 计数=%s (期望 0 = 每臂 leaf 内联)' % (tag, n2))
            if tag == 'w_add3' and n2 != 4:
                bad.append('W1 %s 默认 -O2 main call op 计数=%s (期望 4 = 3 参 不内联, 每臂 直调)' % (tag, n2))
        else:
            bad.append('W1 %s -c 编译失败' % tag)

    # --- W2 嵌套条件表达式 索引 ---
    for tag, code in (('w_tern', P_TERN), ('w_tern3', P_TERN3)):
        exe, res, err = build_run(code, tag, ['-O2'])
        g = gcc_out(code, tag)
        if err:
            bad.append('W2 %s 编译失败: %s' % (tag, err))
        elif res != g:
            bad.append('W2 %s -O2 运行 != gcc: %r vs %r' % (tag, res, g))
        o2, txt = build_o(code, tag + '_o2', ['-O2'], e_mid)
        dv, _ = parse(txt)
        info.append('W2 %-7s devirt=%s' % (tag, dv))
        if dv is None or dv <= 0:
            bad.append('W2 %s 嵌套条件索引 devirt 命中=%s (期望 >0)' % (tag, dv))

    # --- W3 更多元 8 ---
    exe, res, err = build_run(P_EIGHT, 'w_eight', ['-O2'])
    g = gcc_out(P_EIGHT, 'w_eight')
    if err:
        bad.append('W3 w_eight 编译失败: %s' % err)
    elif res != g:
        bad.append('W3 w_eight -O2 运行 != gcc: %r vs %r' % (res, g))
    o2, txt = build_o(P_EIGHT, 'w_eight_o2', ['-O2'], e_mid)
    oi, _ = build_o(P_EIGHT, 'w_eight_noi', ['-O2', '--no-mid-inline'])
    dv, il = parse(txt)
    info.append('W3 w_eight devirt=%s inline=%s' % (dv, il))
    if dv is None or dv <= 0:
        bad.append('W3 w_eight devirt 命中=%s (期望 >0, 8 元表)' % dv)
    if oi:
        ni, _ = op_calls(oi)
        if ni != 8:
            bad.append('W3 w_eight --no-mid-inline main call op 计数=%s (期望 8)' % ni)
    if o2:
        n2, _ = op_calls(o2)
        if n2 != 0:
            bad.append('W3 w_eight 默认 -O2 main call op 计数=%s (期望 0 = 8 臂全内联)' % n2)

    # --- W4 calls 形 leaf 内联 ---
    exe, res, err = build_run(P_LIGHT, 'w_inl_run', ['-O2'])
    o2, txt = build_o(P_LIGHT, 'w_inl_o2', ['-O2'], e_mid)
    oi, txti = build_o(P_LIGHT, 'w_inl_noi', ['-O2', '--no-mid-inline'], e_mid)
    dexe, eres, eerr = build_run(P_LIGHT, 'w_inl_nod', ['-O2', '--no-mid-devirt'])
    dv, il = parse(txt)
    dvi, ili = parse(txti)
    info.append('W4 inline=%s (no-inline 时 inline=%s) devirt=%s' % (il, ili, dv))
    if il is None or il <= 0:
        bad.append('W4 默认 -O2 inline 命中=%s (期望 >0 = 每臂 leaf 内联)' % il)
    if ili is not None and ili != 0:
        bad.append('W4 --no-mid-inline 下 inline 命中=%s (期望 0)' % ili)
    if o2 and oi and rd(o2) == rd(oi):
        bad.append('W4 默认 -O2 产物 == --no-mid-inline 产物（期望 内联有字节差）')
    if dexe and eerr is None:
        x = subprocess.run([dexe], capture_output=True, timeout=60)
        gd = gcc_out(P_LIGHT, 'w_inl_run')
        rr = (x.returncode, (x.stdout or b'').decode('utf-8', 'replace').strip().replace('\r', ''))
        if rr != gd:
            bad.append('W4 --no-mid-devirt 运行 != gcc')
    if oi:
        ni, _ = op_calls(oi)
        if ni != 4:
            bad.append('W4 --no-mid-inline call op 计数=%s (期望 4)' % ni)

    # --- W5 非轻索引 仍拒 ---
    for tag, code in (('w_negmul', P_NEGIL), ('w_negmod', P_NEGMOD)):
        o2, txt = build_o(code, tag + '_o2', ['-O2'], e_mid)
        on, _ = build_o(code, tag + '_nod', ['-O2', '--no-mid-devirt'])
        dv, _ = parse(txt)
        info.append('W5 %-8s devirt=%s' % (tag, dv))
        if dv is None or dv != 0:
            bad.append('W5 %s 非轻索引 devirt 命中=%s (期望 0 = 仍拒)' % (tag, dv))
        if o2 and on and rd(o2) != rd(on):
            bad.append('W5 %s O2 产物 != O2 --no-mid-devirt（期望 不命中）' % tag)

    # --- W6 开关/红线 ---
    on, _ = build_o(P_ADD, 'w_sw_nod', ['-O2', '--no-mid-devirt'])
    oe, txt = build_o(P_ADD, 'w_sw_off', ['-O2'], {'QCC_MID_OFF': 'devirt', 'QCC_IR_STATS': '1'})
    oa, _ = build_o(P_ADD, 'w_sw_all', ['-O2', '--no-mid-all'])
    o1, _ = build_o(P_ADD, 'w_sw_o1', ['-O1'])
    dvo, _ = parse(txt)
    if on and oe and rd(on) != rd(oe):
        bad.append('W6 --no-mid-devirt 产物 != QCC_MID_OFF=devirt 产物')
    if dvo is not None and dvo != 0:
        bad.append('W6 QCC_MID_OFF=devirt devirt 命中=%s (期望 0)' % dvo)
    if oa and o1 and rd(oa) != rd(o1):
        bad.append('W6 -O2 --no-mid-all != -O1 字节')

    shutil.rmtree(w, ignore_errors=True)
    for x in info:
        print('[info] ' + x)
    if bad:
        for b in bad:
            print('[FAIL] ' + b)
        print('== 1b-1/2 devirt 补完 判据: RED ==')
        return 1
    print('== 1b-1/2 devirt 补完 判据: PASS ==')
    return 0


if __name__ == '__main__':
    sys.exit(main())
