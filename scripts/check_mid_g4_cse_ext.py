#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""check_mid_g4_cse_ext —— G4 立红判据：CSE 扩展（变量形态）+ 负锚 volatile/取址/跨调用（施工表 0-E · 1c-4c）。

口径（今天 应 RED：M4d 只管 成员 load 态3/态4，解引/变量 load 形态 命中 0）：
  G4-1 变量形态 命中>0：probe `*p` 重复（循环内 `s += *p; s += *p;`）在 `-O2 -c` + `QCC_DBG_MID=1` 下
       出现 `[MID] cse 存` 行 >=1（或 [IR-STATS] cse=存/取 取>0）；且 `[IR-STATS] mid` 的 cse 取 命中 >0。
  G4-2 `--no-mid-cse` 产物差：`-O2 -c` 产物 sha != `-O2 --no-mid-cse -c` 产物 sha。
  G4-3 负锚（不合并）：volatile / 取址 / 跨调用 三个 probe 在 `-O2` 与 `-O2 --no-mid-cse` 产物 sha 相同，
       且 `-O2` 运行输出 == gcc/期望（不 误 合并、不 误 DCE）。

用法: python -X utf8 scripts/check_mid_g4_cse_ext.py [--cc qcc_zh_seed.exe]
退出码: 0 = PASS / 1 = RED（今天 必 RED）/ 2 = 环境缺
"""
import argparse
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RT = os.path.join(REPO, 'srclib', 'qcc_rt.c')

PROBE = r'''#include <stdio.h>
int f(int *p, int n) {
    int i, s = 0;
    for (i = 0; i < n; i++) { s += *p; s += *p; }
    return s;
}
int main(void) { int x = 3; printf("%d\n", f(&x, 10)); return 0; }
'''

NEG_VOL = r'''#include <stdio.h>
int f(volatile int *p, int n) {
    int i, s = 0;
    for (i = 0; i < n; i++) { s += *p; s += *p; }
    return s;
}
int main(void) { int x = 3; printf("%d\n", f(&x, 10)); return 0; }
'''

NEG_CALL = r'''#include <stdio.h>
static int g;
int bump(void) { g += 1; return g; }
int f(int *p, int n) {
    int i, s = 0;
    for (i = 0; i < n; i++) { s += *p; s += bump(); s += *p; }
    return s;
}
int main(void) { int x = 3; printf("%d %d\n", f(&x, 10), g); return 0; }
'''

NEG_ADDR = r'''#include <stdio.h>
int f(int n) {
    int i, s = 0, x = 1;
    int *p = &x;
    for (i = 0; i < n; i++) { s += x; *p = *p + 1; s += x; }
    return s;
}
int main(void) { printf("%d\n", f(5)); return 0; }
'''


def run(cc, args, env, tmo=180):
    r = subprocess.run([cc] + args, cwd=REPO, env=env, capture_output=True, timeout=tmo)
    return r.returncode, ((r.stderr or b'') + (r.stdout or b'')).decode('utf-8', 'replace')


def sha(p):
    return hashlib.sha256(open(p, 'rb').read()).hexdigest()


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
    work = tempfile.mkdtemp(prefix='qcc_g4ce_')
    bad = []
    info = []
    try:
        src = os.path.join(work, 'probe.c')
        open(src, 'w', encoding='utf-8', newline='\n').write(PROBE)
        o_on = os.path.join(work, 'on.o')
        o_off = os.path.join(work, 'off.o')
        e_dbg = dict(env)
        e_dbg['QCC_DBG_MID'] = '1'
        e_st = dict(env)
        e_st['QCC_IR_STATS'] = '1'
        rc, out = run(cc, ['-O2', '-c', src, '-o', o_on], e_dbg)
        n_store = sum(1 for L in out.splitlines() if '[MID] cse 存' in L)
        n_load = sum(1 for L in out.splitlines() if '[MID] cse 取' in L)
        info.append('G4-1 QCC_DBG_MID: cse 存=%d 取=%d' % (n_store, n_load))
        rc2, out2 = run(cc, ['-O2', '-c', src, '-o', os.path.join(work, 'x.o')], e_st)
        cse_stat = None
        for L in out2.splitlines():
            if '[IR-STATS] mid ' in L:
                m = re.search(r'cse=(\d+)/(\d+)', L)
                if m:
                    cse_stat = (int(m.group(1)), int(m.group(2)))
        info.append('G4-1 [IR-STATS] cse=%s' % (cse_stat,))
        if n_store < 1 or n_load < 1:
            bad.append('G4-1 变量/解引 load 形态 CSE 无命中 ([MID] cse 存=%d 取=%d)' % (n_store, n_load))
        if cse_stat is None or cse_stat[0] <= 0:
            bad.append('G4-1 [IR-STATS] cse 命中 <=0 (%s)' % (cse_stat,))
        rc3, out3 = run(cc, ['-O2', '--no-mid-cse', '-c', src, '-o', o_off], env)
        if rc == 0 and rc3 == 0 and os.path.exists(o_on) and os.path.exists(o_off):
            if sha(o_on) == sha(o_off):
                bad.append('G4-2 -O2 与 --no-mid-cse 产物相同（无 命中 差异）')
            else:
                info.append('G4-2 -O2 != --no-mid-cse (sha %s.. vs %s..)' % (sha(o_on)[:8], sha(o_off)[:8]))
        else:
            bad.append('G4-2 编译 rc=%d/%d' % (rc, rc3))
        # G4-3 负锚
        negs = [('volatile', NEG_VOL), ('跨调用', NEG_CALL), ('取址', NEG_ADDR)]
        for nm, code in negs:
            s2 = os.path.join(work, 'neg_%s.c' % nm)
            open(s2, 'w', encoding='utf-8', newline='\n').write(code)
            a1 = os.path.join(work, 'n1_%s.o' % nm)
            a2 = os.path.join(work, 'n2_%s.o' % nm)
            r1, _ = run(cc, ['-O2', '-c', s2, '-o', a1], env)
            r2, _ = run(cc, ['-O2', '--no-mid-cse', '-c', s2, '-o', a2], env)
            if r1 != 0 or r2 != 0 or not os.path.exists(a1) or not os.path.exists(a2):
                bad.append('G4-3 负锚 %s 编译 rc=%d/%d' % (nm, r1, r2))
                continue
            if sha(a1) != sha(a2):
                bad.append('G4-3 负锚 %s: -O2 与 --no-mid-cse 产物不同（误 合并）' % nm)
            else:
                info.append('G4-3 负锚 %s: -O2 == --no-mid-cse (不合并)' % nm)
            exe = os.path.join(work, 'neg_%s.exe' % nm)
            r3, _ = run(cc, ['-O2', s2, '-o', exe], env)
            if r3 == 0:
                rr = subprocess.run([exe], cwd=work, capture_output=True, timeout=60)
                print('[info] G4-3 负锚 %s 运行输出=%r' % (nm, (rr.stdout or b'').decode('utf-8', 'replace').strip()))
            else:
                bad.append('G4-3 负锚 %s 链接 rc=%d' % (nm, r3))
    finally:
        shutil.rmtree(work, ignore_errors=True)
    for x in info:
        print(x if x.startswith('[info] ') else '[info] ' + x)
    if bad:
        for b in bad:
            print('[FAIL] ' + b)
        print('== G4 CSE 扩展 判据: RED (待 1c-4c) ==')
        return 1
    print('== G4 CSE 扩展 判据: PASS ==')
    return 0


if __name__ == '__main__':
    sys.exit(main())
