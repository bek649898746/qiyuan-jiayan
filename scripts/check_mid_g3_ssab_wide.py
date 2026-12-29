#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""check_mid_g3_ssab_wide —— G3 立红判据：SSAB 四栏（数组/结构/取址）+ 取址负锚（施工表 0-E · 1c-4）。

口径（今天 应 RED：四栏统计 无）：
  G3-1 四栏 可查：`QCC_DUMP=ssab` + `-O2 -c` 的 stderr 有 `[SSAB]` 汇总行，含
       `标量=N 数组=N 结构=N 取址=N` 四栏（契约名 见 check 正则）；且 数组>0 · 结构>0 · 取址>0。
  G3-2 取址负锚：`int x=1; int *p=&x; *p=7; return x;` 在 `-O2`（含 DCE）下
       产物 运行 输出 == 7（取址 变量 未被 DCE 消去写；-O1 也 7 作 对照）。
  G3-3 负锚 形态 正确性：数组/结构/取址 三类 probe 在 -O2 下 运行输出 == gcc -O0（字符串对照 内嵌 期望）。

用法: python -X utf8 scripts/check_mid_g3_ssab_wide.py [--cc qcc_zh_seed.exe]
退出码: 0 = PASS / 1 = RED（今天 必 RED）/ 2 = 环境缺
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

PROBE = r'''#include <stdio.h>
struct S { int a; int b; };
int arr[4] = {10, 20, 30, 40};
int use_arr(int i) { int s = 0; s += arr[i & 3]; s += arr[(i + 1) & 3]; return s; }
int use_struct(struct S *p) { p->a = p->a + 1; p->b = p->b + 2; return p->a + p->b; }
int use_addr(int v) { int x = v; int *p = &x; *p = 7; return x; }
int main(void) {
    struct S s = {1, 2};
    printf("%d %d %d %d\n", use_arr(0), use_struct(&s), use_addr(1), s.a + s.b);
    return 0;
}
'''


def run(cc, args, env, tmo=180):
    r = subprocess.run([cc] + args, cwd=REPO, env=env, capture_output=True, timeout=tmo)
    return r.returncode, ((r.stderr or b'') + (r.stdout or b'')).decode('utf-8', 'replace')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(REPO, 'qcc_zh_seed.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(REPO, a.cc)
    if not os.path.exists(cc):
        print('[环境] 找不到编译器: %s' % cc)
        return 2
    env = dict(os.environ)
    env['QCC_RT_PATH'] = RT
    for k in list(env):
        if k.startswith('QCC_DBG') or k in ('QCC_CODEGEN', 'QCC_DUMP', 'QCC_MID_OFF', 'QCC_IR_STATS', 'QCC_MID_TRACE'):
            env.pop(k, None)
    work = tempfile.mkdtemp(prefix='qcc_g3ss_')
    bad = []
    info = []
    try:
        src = os.path.join(work, 'probe.c')
        open(src, 'w', encoding='utf-8', newline='\n').write(PROBE)
        # G3-1 四栏 dump
        e2 = dict(env)
        e2['QCC_DUMP'] = 'ssab'
        rc, out = run(cc, ['-O2', '-c', src, '-o', os.path.join(work, 'p.o')], e2)
        cols = {}
        for L in out.splitlines():
            if '[SSAB]' in L:
                for name in ('标量', '数组', '结构', '取址'):
                    m = re.search(name + r'[=:：]\s*(\d+)', L)
                    if m:
                        cols[name] = int(m.group(1))
        info.append('G3-1 QCC_DUMP=ssab 行=%d 栏=%s' % (sum(1 for L in out.splitlines() if '[SSAB]' in L), cols))
        if rc != 0 or not cols:
            bad.append('G3-1 QCC_DUMP=ssab 无 [SSAB] 四栏 汇总 (rc=%d)' % rc)
        else:
            for name in ('数组', '结构', '取址'):
                if cols.get(name, 0) <= 0:
                    bad.append('G3-1 四栏 %s = %d (应 >0)' % (name, cols.get(name, 0)))
        # G3-2/G3-3 运行 对照 (期望 11 7 7 5)
        exp = '30 6 7 6'
        outs = {}
        for lvl in ('-O1', '-O2'):
            exe = os.path.join(work, 'p%s.exe' % lvl.replace('-', ''))
            rcx, outx = run(cc, [lvl, src, '-o', exe], env)
            if rcx != 0:
                bad.append('G3-2 编译 %s rc=%d' % (lvl, rcx))
                continue
            rr = subprocess.run([exe], cwd=work, capture_output=True, timeout=60)
            outs[lvl] = (rr.stdout or b'').decode('utf-8', 'replace').strip()
            info.append('G3-2 %s 运行输出=%r (期望 %r)' % (lvl, outs[lvl], exp))
        if outs.get('-O2') != exp:
            bad.append('G3-2 -O2 运行输出 %r != 期望 %r (取址负锚/四栏 形态 未成立)' % (outs.get('-O2'), exp))
        if '-O1' in outs and outs['-O1'] != exp:
            bad.append('G3-2 -O1 对照 输出 %r != %r (环境/探针 问题)' % (outs['-O1'], exp))
    finally:
        shutil.rmtree(work, ignore_errors=True)
    for x in info:
        print('[info] ' + x)
    if bad:
        for b in bad:
            print('[FAIL] ' + b)
        print('== G3 SSAB 四栏 判据: RED (待 1c-4) ==')
        return 1
    print('== G3 SSAB 四栏 判据: PASS ==')
    return 0


if __name__ == '__main__':
    sys.exit(main())
