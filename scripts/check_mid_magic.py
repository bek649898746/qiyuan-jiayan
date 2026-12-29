#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""check_mid_magic —— M4c 判据：32 位常量除法/取模 magic（2026-12-28 · 虾米）。

探针（除数全为编译期常量；gcc -O0 金标准）：
  · sdiv/smod：有符号 /7 /13 /3 /5 /100 /(-7) /(-13) /1000 与对应 %（含正/负被除数、INT_MIN 与 INT_MAX）；
  · sone：/1 /(-2) /2 %1 %2 %8 /8（±1 / 2 幂 —— 不 magic，走既有路径仍须语义正确）；
  · udiv/umod：无符号 /7u /13u /3u /1000u /2147483647u（magic）/3000000000u（>2^31 拒 → idiv 回退）。
断言：
  1. 各档（-O0 / -O1 / -O2 / -O2 --no-mid-magic / -O2 --no-mid-all）运行输出+rc == gcc -O0；
  2. `-O2` 的 `[IR-STATS] mid` 行含 `magic=H/R` 且 H > 0（magic 生效）；
  3. `-O2 --no-mid-magic`：`magic=0/...`（开关关闭）且产物 sha != `-O2`（可观测）；`-O2 --no-mid-all` 产物 == `-O1` 字节；
  4. `-c` 模式：`-O2 -c` != `-O2 --no-mid-magic -c`（对象路径亦生效）；`-O2 --no-mid-all -c` == `-O1 -c`。
退出码: 0 = PASS / 1 = RED
"""
import argparse
import hashlib
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from qcc_codegen import ENV_VAR as _QCGEN  # noqa: E402
from qcc_tmp import tmp_dir  # noqa: E402

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RT = os.path.join(REPO, 'srclib', 'qcc_rt.c')
SRC = r'''#include <stdio.h>
static int sdiv(int x) {
    return x / 7 + x / 13 + x / 3 + x / 5 + x / 100 + x / (-7) + x / (-13) + x / 1000;
}
static int smod(int x) {
    return x % 7 + x % 13 + x % 3 + x % 5 + x % 100 + x % (-7) + x % (-13) + x % 1000;
}
static int sone(int x) {
    return x / 1 + x / (-2) + x / 2 + x % 1 + x % 2 + x % 8 + x / 8;
}
static unsigned udiv(unsigned x) {
    return x / 7u + x / 13u + x / 3u + x / 1000u + x / 2147483647u + x / 3000000000u;
}
static unsigned umod(unsigned x) {
    return x % 7u + x % 13u + x % 3u + x % 1000u + x % 2147483647u + x % 3000000000u;
}
int main(void) {
    int xs[14];
    unsigned us[9];
    unsigned h = 0;
    int i;
    xs[0] = 0; xs[1] = 1; xs[2] = -1; xs[3] = 7; xs[4] = -7; xs[5] = 13; xs[6] = -13;
    xs[7] = 2147483647; xs[8] = -2147483647; xs[9] = 123456789; xs[10] = -987654321;
    xs[11] = 1000000; xs[12] = -1000000; xs[13] = (int)0x80000000u;
    us[0] = 0u; us[1] = 1u; us[2] = 7u; us[3] = 13u; us[4] = 2147483647u;
    us[5] = 2147483648u; us[6] = 4294967295u; us[7] = 123456789u; us[8] = 3000000001u;
    for (i = 0; i < 14; i++) {
        h = h * 31u + (unsigned)sdiv(xs[i]) + (unsigned)smod(xs[i]) + (unsigned)sone(xs[i]);
    }
    for (i = 0; i < 9; i++) {
        h = h * 31u + (udiv(us[i]) & 0x7fffffffu) + (umod(us[i]) & 0x7fffffffu);
    }
    printf("MAGIC %u\n", h);
    return 0;
}
'''


def clean_env():
    e = dict(os.environ)
    for k in (_QCGEN, 'QCC_DUMP', 'QCC_MID_OFF', 'QCC_IR_STATS'):
        e.pop(k, None)
    e['QCC_RT_PATH'] = RT
    return e


def sha(p):
    return hashlib.sha256(open(p, 'rb').read()).hexdigest()[:12]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(REPO, 'qcc_zh_seed.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(REPO, a.cc)
    if not os.path.exists(cc):
        print('[SKIP] 缺编译器: %s' % cc); return 2
    w = tmp_dir('qcc_midmagic')
    src = os.path.join(w, 'mid_magic.c')
    open(src, 'w', encoding='ascii', newline='\n').write(SRC)
    env = clean_env()
    bad = []
    gx = os.path.join(w, 'gcc.exe')
    r = subprocess.run(['gcc', '-O0', '-w', src, '-o', gx], capture_output=True, timeout=120)
    if r.returncode != 0:
        print('[SKIP] gcc 不可用'); return 2
    gr = subprocess.run([gx], capture_output=True, timeout=30)
    gout = (gr.stdout or b'').decode('utf-8', 'replace').strip()
    rows = {}
    mid_line = {}
    for tag, flags in [('O0', ['-O0']), ('O1', ['-O1']), ('O2', ['-O2']),
                       ('O2NOM', ['-O2', '--no-mid-magic']), ('O2ALL', ['-O2', '--no-mid-all'])]:
        exe = os.path.join(w, 'q_%s.exe' % tag)
        e = dict(env); e['QCC_IR_STATS'] = '1'
        rr = subprocess.run([cc] + flags + [src, '-o', exe], capture_output=True, env=e, timeout=120)
        txt = ((rr.stdout or b'') + (rr.stderr or b'')).decode('utf-8', 'replace')
        for l in txt.splitlines():
            if '[IR-STATS] mid opt=' in l:
                mid_line[tag] = l.strip()
        if rr.returncode != 0 or not os.path.exists(exe):
            bad.append('%s compile rc=%d %s' % (tag, rr.returncode, txt[-150:]))
            continue
        rt = subprocess.run([exe], capture_output=True, timeout=30)
        out = (rt.stdout or b'').decode('utf-8', 'replace').strip()
        rows[tag] = (rt.returncode, out, sha(exe))
        if (rt.returncode, out) != (0, gout):
            bad.append('%s 输出/rc != gcc: %r vs %r' % (tag, (rt.returncode, out), (0, gout)))

    def magic_hit(line):
        m = re.search(r'\bmagic=(\d+)/(\d+)', line or '')
        return (int(m.group(1)), int(m.group(2))) if m else None

    h2 = magic_hit(mid_line.get('O2'))
    hn = magic_hit(mid_line.get('O2NOM'))
    if not h2 or h2[0] <= 0:
        bad.append('-O2 magic 命中未 >0: %r (mid=%r)' % (h2, mid_line.get('O2')))
    if hn is None or hn[0] != 0:
        bad.append('-O2 --no-mid-magic 应 magic=0/..: %r (mid=%r)' % (hn, mid_line.get('O2NOM')))
    if 'O2' in rows and 'O2NOM' in rows and rows['O2'][2] == rows['O2NOM'][2]:
        bad.append('-O2 与 -O2 --no-mid-magic 产物相同（magic 无可见差）')
    if 'O2ALL' in rows and 'O1' in rows and rows['O2ALL'][2] != rows['O1'][2]:
        bad.append('-O2 --no-mid-all != -O1 字节 (%s/%s)' % (rows['O2ALL'][2], rows['O1'][2]))
    # -c 模式
    objs = {}
    for tag, flags in [('cO1', ['-O1']), ('cO2', ['-O2']), ('cO2NOM', ['-O2', '--no-mid-magic']),
                       ('cO2ALL', ['-O2', '--no-mid-all'])]:
        obj = os.path.join(w, 'q_%s.o' % tag)
        rr = subprocess.run([cc, '-c', src, '-o', obj] + flags, capture_output=True, env=env, timeout=120)
        if rr.returncode != 0 or not os.path.exists(obj):
            bad.append('-c %s rc=%d' % (tag, rr.returncode)); continue
        objs[tag] = sha(obj)
    if len(objs) == 4:
        if objs['cO2'] == objs['cO2NOM']:
            bad.append('-c: -O2 与 --no-mid-magic 对象相同（magic 未生效）')
        if objs['cO2ALL'] != objs['cO1']:
            bad.append('-c: -O2 --no-mid-all != -O1')
    print('[magic] gcc=%r qcc=%r' % (gout, {k: v[1] for k, v in rows.items()}))
    print('[magic] -O2 mid: %s' % (mid_line.get('O2', '(none)')[:180]))
    print('[magic] -O2 --no-mid-magic mid: %s' % (mid_line.get('O2NOM', '(none)')[:180]))
    print('[magic] sha12: %s' % ' '.join('%s=%s' % (k, v[2]) for k, v in rows.items()))
    if bad:
        print('== M4c magic 判据: FAIL ==')
        for b in bad:
            print('  - ' + b)
        return 1
    print('== M4c magic 判据: PASS ==')
    return 0


if __name__ == '__main__':
    sys.exit(main())
