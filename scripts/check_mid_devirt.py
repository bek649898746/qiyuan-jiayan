#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""check_mid_devirt —— P2-A M5c 判据：静态函数指针表 devirtualization（位 2048 · --no-mid-devirt；2026-12-29 · 虾米）。

口径（施工表 v2 · P2-A M5c 首切片）：
  * 现象：`static fn_t table[4] = {op0..3}; table[i & 3](s)` 仍走间接调用（call *r10）。
  * 切片：-O2 下、Win64（非 ELF -c）、被调者 是 `节点_下标(static 表变量, 纯整 索引)`，B-6 静读 证明 该表 immutable
    （未写/未逃逸/未坏/全元素 函数指针 类2），宽==8、元数 1..8、函数名 有效（建表时 拷名；消费时 按名 查 当前函数序——函数表 通过2 重排）；
    纯整 索引用 `中端m5c纯`（按 AST 型别/节值表，不依赖 暂弊.算子 —— 记录遍/重放遍 判定一致，避免 首遍 reloc 残留）；
    且 首轮==0（<=4 参）/非 sret /非 结构返丢弃。
    → 发射 小 switch：索引求值(护 rcx/rdx/r8/r9 压栈) → cmp r10d,k + call opX → 末标；default 仍 原 间接调用（越界 UB 同原）。
  * 开关：--no-mid-devirt / QCC_MID_OFF=devirt / --no-mid-all（32767 含 2048）；-O0/-O1 不动；[IR-STATS] mid devirt=命中；
    QCC_DBG_MID → `[MID] devirt 节=.. 表=.. 数=..`。
判据：
  SRC_TABLE：calls bench 形（4 static 函数 + static fn_t table[4] + 循环 table[i & 3](s)）：
    O0/O1/O2 输出+rc == gcc；-O2（1b-1 补完：每臂 leaf 内联）main 段 call op0..3 计数 == 0 且 [IR-STATS] mid inline 命中 >0；-O2 --no-mid-inline 计数 == 4（直调 臂）；-O1 == 0；--no-mid-devirt / --no-mid-all / QCC_MID_OFF=devirt == 0 且 --no-mid-all -c == -O1 -c；
    -O2 产物 != -O1；DBG: [MID] devirt >=1 且 [IR-STATS] mid devirt 命中 >0。
  负例（均 O2 main 段 call op 计数 == 0 且 O2 产物 == O2 --no-mid-devirt 产物）：
    WR（其他函数 写 表）、ESC（取址 逃逸 p = table）、NOSTATIC（非 static 全局表）、IMPURE（索引 含调用）。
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

SRC_TABLE = r'''#include <stdio.h>
typedef int (*fn_t)(int);
static int op0(int x) { return x + 3; }
static int op1(int x) { return x * 5 + 1; }
static int op2(int x) { return (x ^ 17) - 2; }
static int op3(int x) { return x - 7; }
static fn_t table[4] = { op0, op1, op2, op3 };
int main(void) {
    int i, s = 1;
    for (i = 0; i < 2000; i++) {
        int t = table[i & 3](s);
        s = (t + (i & 255) + 11) & 0x7fffffff;
        s = (s ^ (s >> 3)) & 0x7fffffff;
    }
    printf("%d\n", s);
    return 0;
}
'''

SRC_NEG_WR = r'''#include <stdio.h>
typedef int (*fn_t)(int);
static int op0(int x) { return x + 3; }
static int op1(int x) { return x * 5 + 1; }
static fn_t table[2] = { op0, op1 };
static void poke(int k, fn_t f) { table[k] = f; }
int main(void) { int i, s = 1; for (i = 0; i < 100; i++) { poke(i & 1, op0); s = table[i & 1](s) & 0xffff; } printf("%d\n", s); return 0; }
'''

SRC_NEG_ESC = r'''#include <stdio.h>
typedef int (*fn_t)(int);
static int op0(int x) { return x + 3; }
static int op1(int x) { return x * 5 + 1; }
static fn_t table[2] = { op0, op1 };
int main(void) { fn_t *p = table; int i, s = 1; for (i = 0; i < 100; i++) { s = p[i & 1](s) & 0xffff; } printf("%d\n", s); return 0; }
'''

SRC_NEG_NS = r'''#include <stdio.h>
typedef int (*fn_t)(int);
static int op0(int x) { return x + 3; }
static int op1(int x) { return x * 5 + 1; }
fn_t table[2] = { op0, op1 };
int main(void) { int i, s = 1; for (i = 0; i < 100; i++) { s = table[i & 1](s) & 0xffff; } printf("%d\n", s); return 0; }
'''

SRC_NEG_IMP = r'''#include <stdio.h>
typedef int (*fn_t)(int);
static int op0(int x) { return x + 3; }
static int op1(int x) { return x * 5 + 1; }
static fn_t table[2] = { op0, op1 };
static int kk = 0;
static int idx(void) { kk++; return kk & 1; }
int main(void) { int i, s = 1; for (i = 0; i < 100; i++) { s = table[idx()](s) & 0xffff; } printf("%d\n", s); return 0; }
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
    w = tmp_dir('qcc_m5c')
    env = clean_env()
    bad = []

    def gcc_build(code, tag):
        sp = os.path.join(w, 'g_%s.c' % tag)
        open(sp, 'w', encoding='ascii', newline='\n').write(code)
        g = os.path.join(w, 'g_%s.exe' % tag)
        gr = subprocess.run(['gcc', '-O0', '-w', sp, '-o', g], capture_output=True, timeout=120)
        if gr.returncode != 0:
            return None
        rt = subprocess.run([g], capture_output=True, timeout=60)
        return (rt.returncode, (rt.stdout or b'').decode('utf-8', 'replace').strip().replace('\r', ''))

    def build_run(sp, tag, flags, env2=None):
        exe = os.path.join(w, '%s_%s.exe' % (tag, '_'.join(f.strip('-') for f in flags)))
        e = dict(env)
        if env2:
            e.update(env2)
        rr = subprocess.run([cc] + flags + [sp, '-o', exe], capture_output=True, env=e, timeout=120)
        txt = ((rr.stdout or b'') + (rr.stderr or b'')).decode('utf-8', 'replace')
        if rr.returncode != 0 or not os.path.exists(exe):
            return None, None, 'compile rc=%d %s' % (rr.returncode, txt[-160:])
        rt = subprocess.run([exe], capture_output=True, timeout=60)
        out = (rt.stdout or b'').decode('utf-8', 'replace').strip().replace('\r', '')
        return exe, (rt.returncode, out), None

    def build_o(sp, tag, flags, env2=None):
        o = os.path.join(w, '%s.o' % tag)
        e = dict(env)
        if env2:
            e.update(env2)
        rr = subprocess.run([cc, '-c'] + flags + [sp, '-o', o], capture_output=True, env=e, timeout=120)
        if rr.returncode != 0 or not os.path.exists(o):
            return None, 'compile rc=%d' % rr.returncode
        return o, None

    def op_calls(o):
        try:
            d = subprocess.run(['objdump', '-dr', o], capture_output=True, timeout=60)
        except Exception as ex:
            return None, 'objdump 不可用: %s' % ex
        t = (d.stdout or b'').decode('utf-8', 'replace')
        i = t.find('<main>')
        if i < 0:
            return None, 'objdump 无 <main>'
        j = t.find('\n\n', i)
        seg = t[i:j if j > 0 else len(t)]
        lines = seg.splitlines()
        n = 0
        for k, l in enumerate(lines):
            if re.search(r'\bcall\b', l):
                if re.search(r'<op[0-3]>', l):
                    n += 1
                    continue
                if k + 1 < len(lines) and re.search(r'REL32\s+op[0-3]\b', lines[k + 1]):
                    n += 1
        return n, None

    sp = os.path.join(w, 'in_table.c')
    open(sp, 'w', encoding='ascii', newline='\n').write(SRC_TABLE)
    g_exp = gcc_build(SRC_TABLE, 'table')
    if g_exp is None:
        bad.append('SRC_TABLE gcc 失败'); g_exp = (0, '')
    exes = {}
    for tag, fl in (('O0', ['-O0']), ('O1', ['-O1']), ('O2', ['-O2']), ('O2nod', ['-O2', '--no-mid-devirt']),
                    ('O2all', ['-O2', '--no-mid-all'])):
        exe, res, err = build_run(sp, 'table_' + tag, fl)
        if err:
            bad.append('SRC_TABLE %s %s' % (tag, err)); continue
        exes[tag] = exe
        if res != g_exp:
            bad.append('SRC_TABLE %s 输出/rc != gcc: %r vs %r' % (tag, res, g_exp))
    exe, res, err = build_run(sp, 'table_offenv', ['-O2'], {'QCC_MID_OFF': 'devirt'})
    if err:
        bad.append('SRC_TABLE offenv %s' % err)
    else:
        exes['offenv'] = exe
        if res != g_exp:
            bad.append('SRC_TABLE offenv 输出/rc != gcc')
    rd = lambda p: open(p, 'rb').read() if p and os.path.exists(p) else None
    if all(k in exes for k in ('O2', 'O1', 'O2nod', 'O2all', 'offenv')):
        if rd(exes['O2']) == rd(exes['O1']):
            bad.append('-O2 产物 == -O1 产物（期望有差）')
        if rd(exes['O2nod']) == rd(exes['O2']):
            bad.append('--no-mid-devirt 产物 == -O2 产物（期望有差/回退）')
        if rd(exes['O2all']) != rd(exes['O1']):
            bad.append('--no-mid-all != -O1')
        if rd(exes['offenv']) != rd(exes['O2nod']):
            bad.append('QCC_MID_OFF=devirt != --no-mid-devirt')
    else:
        bad.append('缺产物比较 exe: %r' % (sorted(exes.keys()),))
    # -c 计数
    def oc(o, tag):
        n, err = op_calls(o)
        if err:
            bad.append('%s: %s' % (tag, err)); return None
        return n
    o2, e2 = build_o(sp, 'T_o2', ['-O2'], {'QCC_IR_STATS': '1'})
    oin, ein = build_o(sp, 'T_inlno', ['-O2', '--no-mid-inline'])
    o1, e1 = build_o(sp, 'T_o1', ['-O1'])
    onod, e3 = build_o(sp, 'T_nod', ['-O2', '--no-mid-devirt'])
    oall, e4 = build_o(sp, 'T_all', ['-O2', '--no-mid-all'])
    offo, e5 = build_o(sp, 'T_off', ['-O2'], {'QCC_MID_OFF': 'devirt'})
    n2 = oc(o2, '-O2') if o2 else (bad.append('T_o2 编译失败') or None)
    nin = oc(oin, '-O2 --no-mid-inline') if oin else (bad.append('T_inlno 编译失败') or None)
    n1 = oc(o1, '-O1') if o1 else (bad.append('T_o1 编译失败') or None)
    nnod = oc(onod, '-O2 --no-mid-devirt') if onod else None
    nall = oc(oall, '-O2 --no-mid-all') if oall else None
    noff = oc(offo, '-O2 OFF=devirt') if offo else None
    if n2 is not None and n2 != 0:
        bad.append('SRC_TABLE -O2 main 段 call op 计数 = %s (期望 0 = 每臂 leaf 内联)' % n2)
    if nin is not None and nin != 4:
        bad.append('SRC_TABLE -O2 --no-mid-inline main 段 call op 计数 = %s (期望 4 = 每臂直调)' % nin)
    # inline 命中：从 -O2 -c stats 取
    _rs = subprocess.run([cc, '-c', '-O2', sp, '-o', os.path.join(w, 'T_stat.o')], capture_output=True, env={**env, 'QCC_IR_STATS': '1'}, timeout=120)
    _st = ((_rs.stdout or b'') + (_rs.stderr or b'')).decode('utf-8', 'replace')
    _m = re.search(r'\[IR-STATS\]\s+mid\s+.*?\binline=(\d+)/(\d+)', _st)
    if not _m or int(_m.group(1)) <= 0:
        bad.append('SRC_TABLE -O2 [IR-STATS] mid inline 命中 = %s (期望 >0 = 每臂 leaf 内联)' % (_m.group(0) if _m else '缺'))
    for tag, n in (('-O1', n1), ('--no-mid-devirt', nnod), ('--no-mid-all', nall), ('OFF=devirt', noff)):
        if n is not None and n != 0:
            bad.append('SRC_TABLE %s main 段 call op 计数 = %s (期望 0)' % (tag, n))
    if n1 is not None and nin is not None and n1 == nin:
        bad.append('-O2 --no-mid-inline 与 -O1 call op 计数 相同（期望 devirt 直调 有差）')
    if o2 and o1:
        if rd(o2) == rd(o1):
            bad.append('-O2 -c == -O1 -c（期望有差）')
    if oall and o1:
        if rd(oall) != rd(o1):
            bad.append('-O2 --no-mid-all -c != -O1 -c')
    # DBG / stats
    e = dict(env); e['QCC_DBG_MID'] = '1'; e['QCC_IR_STATS'] = '1'
    rr = subprocess.run([cc, '-O2', sp, '-o', os.path.join(w, 'T_dbg.exe')], capture_output=True, env=e, timeout=120)
    dtxt = ((rr.stdout or b'') + (rr.stderr or b'')).decode('utf-8', 'replace')
    ndev = len(re.findall(r'\[MID\]\s+devirt\s+节=', dtxt))
    if ndev < 1:
        bad.append('QCC_DBG_MID: [MID] devirt 行 = %d (期望 >=1)' % ndev)
    m = re.search(r'\[IR-STATS\]\s+mid\s+.*?\bdevirt=(\d+)/(\d+)', dtxt)
    if not m:
        bad.append('[IR-STATS] mid 缺 devirt= 字段')
    elif int(m.group(1)) <= 0:
        bad.append('[IR-STATS] mid devirt 命中 = %s (期望 >0)' % m.group(1))
    e2 = dict(env); e2['QCC_DBG_MID'] = '1'
    rr2 = subprocess.run([cc, '-O2', '--no-mid-devirt', sp, '-o', os.path.join(w, 'T_dbgno.exe')], capture_output=True, env=e2, timeout=120)
    ndtxt = ((rr2.stdout or b'') + (rr2.stderr or b'')).decode('utf-8', 'replace')
    if '[MID] devirt' in ndtxt:
        bad.append('--no-mid-devirt 下仍出现 [MID] devirt 行')
    # 负例
    for tag, code in (('wr', SRC_NEG_WR), ('esc', SRC_NEG_ESC), ('nostatic', SRC_NEG_NS), ('impure', SRC_NEG_IMP)):
        spn = os.path.join(w, 'in_%s.c' % tag)
        open(spn, 'w', encoding='ascii', newline='\n').write(code)
        on, er = build_o(spn, 'N_%s_o2' % tag, ['-O2'])
        od, er2 = build_o(spn, 'N_%s_nod' % tag, ['-O2', '--no-mid-devirt'])
        if er or er2:
            bad.append('%s 编译失败: %s %s' % (tag, er, er2)); continue
        nn = oc(on, 'N_%s -O2' % tag)
        if nn is not None and nn != 0:
            bad.append('%s 负例 -O2 main 段 call op 计数 = %s (期望 0 — 不 devirt)' % (tag, nn))
        if rd(on) != rd(od):
            bad.append('%s 负例 O2 != O2 --no-mid-devirt (期望 不命中)' % tag)
    print('[devirt] -O2 op 计数=%s -O1=%s nod=%s all=%s off=%s' % (n2, n1, nnod, nall, noff))
    if bad:
        print('== P2-A M5c 静态函数指针表 devirt 判据: FAIL ==')
        for b in bad:
            print('  - ' + b)
        return 1
    print('== P2-A M5c 静态函数指针表 devirt 判据: PASS ==')
    return 0


if __name__ == '__main__':
    sys.exit(main())
