#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""check_mid_licm_wide —— 1d-1c LICM 扩面（do-while / goto）立红判据（2026-12-29 虾米 · 批次 1）。

口径（今天 必 RED：do-while / goto 循环 licm 命中 = 0；while 对照 今天 已 >0）：
  L0 对照 while 循环（`while(i<n){ s += a*b; i++; }`）：`-O2 -c`（QCC_IR_STATS=1 / QCC_DBG_MID=1）licm 命中 > 0。
  L1 do-while 循环（`do { s += a*b; i++; } while(i<n);`）：licm 命中 > 0。
      （根：`IR发节点` 抽跳 的 `后判` 分支不调 `中端提前`；`中端提前` 内 `中端提后判L` 钩子与 58901「态4 载 hoist 仅 后判」已预埋）
  L2 goto 循环（`Ltop: if(i>=n) goto Lend; s += a*b; i++; goto Ltop; Lend:`）：licm 命中 > 0。
      （CFG 自然循环 `loop=1` 已由 构环统/支配判 识别；需 1d-1c 以 CFG 自然循环（支配判 回边，非 R803）接入 LICM，
       条件：出口唯一 + header 唯一非回边前驱（天然 preheader，不克隆块）；与 K6 互斥）
  L3 语义守：三探针 `-O2` 产物运行输出 == `60`（3*4*5）；`-O1` 同。

用法: python -X utf8 scripts/check_mid_licm_wide.py [--cc qcc_zh_seed.exe]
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

CASES = {
    'while': r'''#include <stdio.h>
int f(int a, int b, int n) { int i = 0, s = 0; while (i < n) { s += a * b; i++; } return s; }
int main(void) { printf("%d\n", f(3, 4, 5)); return 0; }
''',
    'do_while': r'''#include <stdio.h>
int f(int a, int b, int n) { int i = 0, s = 0; do { s += a * b; i++; } while (i < n); return s; }
int main(void) { printf("%d\n", f(3, 4, 5)); return 0; }
''',
    'goto': r'''#include <stdio.h>
int f(int a, int b, int n) {
    int i = 0, s = 0;
Ltop: if (i >= n) goto Lend;
    s += a * b; i++;
    goto Ltop;
Lend: return s;
}
int main(void) { printf("%d\n", f(3, 4, 5)); return 0; }
''',
}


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
    work = tempfile.mkdtemp(prefix='qcc_licmw_')
    bad = []
    info = []
    try:
        hits = {}
        for name, code in CASES.items():
            src = os.path.join(work, 'licm_%s.c' % name)
            open(src, 'w', encoding='utf-8', newline='\n').write(code)
            o = os.path.join(work, 'licm_%s.o' % name)
            e = dict(env)
            e['QCC_IR_STATS'] = '1'
            e['QCC_DBG_MID'] = '1'
            r = subprocess.run([cc, '-O2', '-c', src, '-o', o], cwd=REPO, env=e, capture_output=True, timeout=180)
            out = ((r.stdout or b'') + (r.stderr or b'')).decode('utf-8', 'replace')
            h = 0
            rej = 0
            for L in out.splitlines():
                if '[IR-STATS] mid ' in L:
                    m = re.search(r'licm=(\d+)/(\d+)', L)
                    if m:
                        h, rej = int(m.group(1)), int(m.group(2))
            hoist_lines = sum(1 for L in out.splitlines() if '[MID] licm hoist=' in L)
            hits[name] = (h, rej, hoist_lines)
            info.append('%-8s rc=%d licm=%d/%d [MID]licm行=%d' % (name, r.returncode, h, rej, hoist_lines))
            if r.returncode != 0:
                bad.append('L 编译 %s rc=%d' % (name, r.returncode))
            # L3 语义
            exe = os.path.join(work, 'licm_%s.exe' % name)
            r2 = subprocess.run([cc, '-O2', src, '-o', exe], cwd=REPO, env=env, capture_output=True, timeout=180)
            if r2.returncode == 0:
                x = subprocess.run([exe], cwd=work, capture_output=True, timeout=60)
                xo = (x.stdout or b'').decode('utf-8', 'replace').strip()
                info.append('%-8s -O2 运行=%r (期望 60)' % (name, xo))
                if xo != '60':
                    bad.append('L3 语义 %s 输出 %r != 60' % (name, xo))
            else:
                bad.append('L3 链接 %s rc=%d' % (name, r2.returncode))
        if hits.get('while', (0,))[0] <= 0:
            bad.append('L0 while 对照 licm 命中=0（不该：基线 while 今天已 >0）')
        if hits.get('do_while', (0,))[0] <= 0:
            bad.append('L1 do-while licm 命中=0（1d-1c 待接入：后判 分支 未调中端提前）')
        if hits.get('goto', (0,))[0] <= 0:
            bad.append('L2 goto 循环 licm 命中=0（1d-1c 待接入：CFG 自然循环 header 接入 LICM）')
    finally:
        shutil.rmtree(work, ignore_errors=True)
    for x in info:
        print('[info] ' + x)
    if bad:
        for b in bad:
            print('[FAIL] ' + b)
        print('== 1d-1c LICM 扩面(do-while/goto) 判据: RED (待 1d-1c) ==')
        return 1
    print('== 1d-1c LICM 扩面(do-while/goto) 判据: PASS ==')
    return 0


if __name__ == '__main__':
    sys.exit(main())
