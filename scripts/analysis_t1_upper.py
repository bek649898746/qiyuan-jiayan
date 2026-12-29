#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""analysis_t1_upper.py — 学术落地套 T1 判决实验 · 路 A (只读; 不改甲言源码)

问题: 甲言 `-Opt` 只值 1.04×, 是「文本层(47 类窥孔)天花板」还是「实现没做到」?
路 A (与 D1608 T1 同法):
  1. 同轮 gcc (C:\\mingw-w64\\bin\\gcc.exe, 显式 `-march=znver3`) `-O0 -S` 取 6 bench 汇编;
  2. 按 窥孔 形态族 数 gcc -O0 汇编中「可套用位置」条数 (保守: 每个位置至多省 1 条指令; push/pop 对省 2):
       A. 存后即取 (store → reload 同帧槽)               : 1 条
       B. 取帧后紧跟算术/比较 (可折成 内存操作数 形态)     : 1 条
       C. 立即数先装寄存器再存帧 (立即直存)                : 1 条
       D. 非入口 push/pop 对 (可消掉)                      : 2 条
       E. 跳到下一行 (jmp .Lx 紧接 .Lx:)                   : 1 条
  3. 上界 = sum(机会数) / 总指令数 ⟹ 换算「若全部折掉可减多少指令/相当于多少 ×」。
  判: 上界 <=5-10% ⟹ (a) 文本层天花板; 1.3-1.4× ⟹ (b) 走 B。
用法: python -X utf8 scripts/analysis_t1_upper.py [--gcc C:\\mingw-w64\\bin\\gcc.exe] [--json out.json]
"""
import argparse, json, os, re, shutil, subprocess, sys, tempfile
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BENCH = ['loopsum', 'bitops', 'frames', 'ptrchain', 'bigbench', 'calls']

def parse_ins(path):
    funcs = []
    cur = None
    for l in open(path, encoding='utf-8', errors='replace'):
        if l.startswith('\t'):
            s = l.strip()
            if not s or s.startswith('.') or s.startswith('#'):
                continue
            if cur is not None:
                cur['ins'].append(s)
        else:
            m = re.match(r'^([A-Za-z_][A-Za-z0-9_]*):', l)
            if m:
                cur = {'name': m.group(1), 'ins': []}
                funcs.append(cur)
            elif l.strip().startswith('.') and cur is not None and re.match(r'^\.L[0-9A-Za-z_]+:', l.strip()):
                cur['ins'].append(l.strip())  # local label marker for jmp-next detection
    return funcs

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--gcc', default=r'C:\mingw-w64\bin\gcc.exe')
    ap.add_argument('--march', default='znver3')
    ap.add_argument('--json', default='')
    a = ap.parse_args()
    if not os.path.exists(a.gcc):
        print('[环境] 缺 gcc:', a.gcc); return 2
    wd = tempfile.mkdtemp(prefix='qcc_t1_')
    res = {'gcc': subprocess.run([a.gcc, '--version'], capture_output=True).stdout.decode('utf-8', 'replace').splitlines()[0],
           'march': a.march, 'bench': {}}
    try:
        for b in BENCH:
            c = os.path.join(ROOT, 'bench', b + '.c')
            out = os.path.join(wd, b + '.s')
            r = subprocess.run([a.gcc, '-O0', '-march=' + a.march, '-S', c, '-o', out], capture_output=True, timeout=60)
            if r.returncode != 0:
                print('gcc fail', b, r.stderr.decode('utf-8', 'replace')[:200]); continue
            funcs = parse_ins(out)
            tot = 0; opp = {'A_store_reload': 0, 'B_load_then_arith': 0, 'C_imm_then_store': 0,
                            'D_push_pop_pair': 0, 'E_jmp_next': 0}
            for f in funcs:
                ins = f['ins']; tot += sum(1 for x in ins if not x.startswith('.'))
                for i in range(len(ins)):
                    x = ins[i]; nx = ins[i + 1] if i + 1 < len(ins) else ''
                    # A: mov %reg, disp(%rbp)  then  mov disp(%rbp), %reg2
                    m1 = re.match(r'^mov[a-z]*\s+(%[a-z0-9]+),\s*(-?\d+\(%rbp\))$', x)
                    if m1 and re.match(r'^mov[a-z]*\s+' + re.escape(m1.group(2)) + r',\s*%[a-z0-9]+$', nx):
                        opp['A_store_reload'] += 1
                    # B: mov disp(%rbp), %reg  then arith/cmp on same %reg with another operand
                    m2 = re.match(r'^mov[a-z]*\s+(-?\d+\(%rbp\)),\s*(%[a-z0-9]+)$', x)
                    if m2:
                        m3 = re.match(r'^(add|sub|and|or|xor|imul|cmp|test)[a-z]*\s+', nx)
                        if m3 and m2.group(2) in nx:
                            opp['B_load_then_arith'] += 1
                    # C: mov $imm, %eax/%reg  then  mov %reg, disp(%rbp)
                    m4 = re.match(r'^mov[a-z]*\s+\$(-?\d+),\s*(%[a-z0-9]+)$', x)
                    if m4 and re.match(r'^mov[a-z]*\s+' + re.escape(m4.group(2)) + r',\s*-?\d+\(%rbp\)$', nx):
                        opp['C_imm_then_store'] += 1
                    # D: pushq %r ... next popq %r (adjacent push/pop) — 非 rbp 帧指针
                    m5 = re.match(r'^pushq\s+(%[a-z0-9]+)$', x)
                    if m5 and m5.group(1) != '%rbp' and re.match(r'^popq\s+' + re.escape(m5.group(1)) + r'$', nx):
                        opp['D_push_pop_pair'] += 1
                    # E: jmp .Lx followed by label .Lx:
                    m6 = re.match(r'^jmp\s+(\.L[0-9A-Za-z_]+)$', x)
                    if m6 and nx.strip() == m6.group(1) + ':':
                        opp['E_jmp_next'] += 1
            save = opp['A_store_reload'] + opp['B_load_then_arith'] + opp['C_imm_then_store'] + opp['D_push_pop_pair'] * 2 + opp['E_jmp_next']
            pct = (save * 100.0 / tot) if tot else 0.0
            res['bench'][b] = {'insns': tot, 'opp': opp, 'save_upper': save, 'upper_pct': round(pct, 2)}
            print('%-8s ins=%4d A=%3d B=%3d C=%3d D=%3d(×2) E=%3d save<=%4d => upper=%5.2f%%' % (
                b, tot, opp['A_store_reload'], opp['B_load_then_arith'], opp['C_imm_then_store'],
                opp['D_push_pop_pair'], opp['E_jmp_next'], save, pct))
        ts = sum(v['insns'] for v in res['bench'].values())
        sv = sum(v['save_upper'] for v in res['bench'].values())
        res['total'] = {'insns': ts, 'save_upper': sv, 'upper_pct': round(sv * 100.0 / ts, 2) if ts else 0}
        print('TOTAL ins=%d save_upper=%d upper_pct=%.2f%%  (口径: 本地形态族近似下界; 每位置至多省1条, push/pop 2条)' % (ts, sv, res['total']['upper_pct']))
        if a.json:
            open(a.json, 'w', encoding='utf-8').write(json.dumps(res, ensure_ascii=False, indent=1))
            print('json:', a.json)
    finally:
        shutil.rmtree(wd, ignore_errors=True)
    return 0

if __name__ == '__main__':
    sys.exit(main())
