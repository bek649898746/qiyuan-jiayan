#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""check_mid_promo —— 中端二阶段 K4v 循环标量寄存提升判据（-O2 发射期；位 32 promo）。

探针含 8 字节 (long long) 与 32 位 (int / unsigned int) 两种 8B/4B 循环标量（i/s + 只读 n），
覆盖：循环前 load、体内 载/存/增减/整比帧立 重定向、出口写回、累加器原地融合（加/异或）、
只读变量不占提升寄存器（n 不提升）、提升循环旋转。gcc -O0 为金标准。

断言：
  1. -O0 / -O1 / -O2 / -O2 --no-mid-promo / -O2 QCC_MID_OFF=promo / -O2 --no-mid-all 运行输出 == gcc；
  2. -O2 产物 != -O1 产物；-O2 --no-mid-promo 与 -O2 有可见差且 == QCC_MID_OFF=promo；
  3. -O2 --no-mid-all == -O1；
  4. QCC_DBG_MID=1：-O2 有 `[MID] promo 开` 与 `[MID] promo 融` 行；-O1 / --no-mid-promo 无 `promo`；
  5. -c：-O2 -c != -O1 -c；-O2 --no-mid-all -c == -O1 -c。
退出码: 0 = PASS / 1 = RED
"""
import argparse
import hashlib
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from qcc_tmp import tmp_dir  # noqa: E402

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RT = os.path.join(REPO, 'srclib', 'qcc_rt.c')
SRC = r'''#include <stdio.h>
static long long sum8(long long n) { long long i, s = 0; for (i = 0; i < 300; i++) s += (i & 7) + n; return s + n; }
static int sum4(int n) { int i, s = 0; for (i = 0; i < 300; i++) s += (i & 7) + n; return s + n; }
static unsigned int acc32(unsigned int n) { unsigned int i, s = 1; for (i = 0; i < 100; i++) s ^= n; return s + i; }
int main(void) {
    long long a = sum8(1000000007LL);
    int b = sum4(12345);
    unsigned int c = acc32(0x12345678u);
    printf("%lld %d %u\n", a, b, c);
    return 0;
}
'''


def sha(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        h.update(f.read())
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(REPO, 'qcc_zh_seed.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(REPO, a.cc)
    w = tmp_dir('qcc_midpromo')
    src = os.path.join(w, 'mid_promo.c')
    open(src, 'w', encoding='ascii', newline='\n').write(SRC)
    gx = os.path.join(w, 'gcc.exe')
    gr = subprocess.run(['gcc', '-O0', src, '-o', gx], capture_output=True)
    if gr.returncode != 0:
        print('FAIL gcc 金标准编译失败'); return 1
    expect = (subprocess.run([gx], capture_output=True).stdout or b'').decode('utf-8', 'replace').strip()
    env0 = {k: v for k, v in os.environ.items() if k not in ('QCC_IR_STATS', 'QCC_DUMP', 'QCC_MID_OFF', 'QCC_DBG_MID')}
    env0['QCC_RT_PATH'] = RT
    bad = []
    exe = {}

    def comp(flags, extra=None, tag=''):
        env = dict(env0)
        if extra:
            env.update(extra)
        out = os.path.join(w, tag)
        r = subprocess.run([cc] + flags + [src, '-o', out], capture_output=True, env=env, cwd=w)
        return r.returncode, out, (r.stdout or b'') + (r.stderr or b'')

    for tag, flags, extra in [('O0', ['-O0'], None), ('O1', ['-O1'], None),
                              ('O2', ['-O2'], {'QCC_DBG_MID': '1'}),
                              ('O2NO', ['-O2', '--no-mid-promo'], {'QCC_DBG_MID': '1'}),
                              ('O2ENV', ['-O2'], {'QCC_MID_OFF': 'promo'}),
                              ('O2ALL', ['-O2', '--no-mid-all'], None)]:
        rc, out, txt = comp(flags, extra, tag + '.exe')
        if rc != 0:
            bad.append('%s compile rc=%d' % (tag, rc)); continue
        exe[tag] = out
        rr = subprocess.run([out], capture_output=True)
        got = (rr.stdout or b'').decode('utf-8', 'replace').strip()
        if rr.returncode != 0 or got != expect:
            bad.append('%s run rc=%d out=%r != %r' % (tag, rr.returncode, got, expect))
        t = txt.decode('utf-8', 'replace')
        lines = t.splitlines()
        opens = [l for l in lines if '[MID] promo 开' in l]
        fus = [l for l in lines if '[MID] promo 融' in l]
        anys = [l for l in lines if ('[MID] promo ' in l) and ('promo hoist' not in l)]
        if tag == 'O2':
            if len(opens) < 2:
                bad.append('O2 promo 开 行 <2 (8B/32B 两循环应各一): %d' % len(opens))
            if len(fus) < 1:
                bad.append('O2 promo 融 行 <1 (累加器原地融合未生效)')
        if tag == 'O1' and anys:
            bad.append('O1 出现 promo 行 (%d)' % len(anys))
        if tag == 'O2NO' and anys:
            bad.append('O2 --no-mid-promo 出现 promo 行 (%d)' % len(anys))
    if len(exe) == 6:
        h = {k: sha(v) for k, v in exe.items()}
        if not (h['O2'] != h['O1']):
            bad.append('O2 产物 == O1 (提升未生效)')
        if not (h['O2NO'] != h['O2']):
            bad.append('O2 --no-mid-promo == 全开 (关 promo 无可见差)')
        if not (h['O2ENV'] == h['O2NO']):
            bad.append('O2 QCC_MID_OFF=promo != --no-mid-promo')
        if not (h['O2ALL'] == h['O1']):
            bad.append('O2 --no-mid-all != O1')
    objs = {}
    for tag, flags in [('cO1', ['-O1', '-c']), ('cO2', ['-O2', '-c']),
                       ('cOFF', ['-O2', '--no-mid-all', '-c'])]:
        rc, out, txt = comp(flags, None, tag + '.o')
        if rc != 0:
            bad.append('%s rc=%d' % (tag, rc)); continue
        objs[tag] = sha(out)
    if len(objs) == 3:
        if not (objs['cO2'] != objs['cO1']):
            bad.append('-c: O2 对象 == O1 (提升未生效)')
        if not (objs['cOFF'] == objs['cO1']):
            bad.append('-c: O2 全关 != O1')
    for b in bad:
        print('FAIL', b)
    print('== K4v 循环标量寄存提升 (8B/32B + 融合 + 只读过滤) 判据: %s ==' % ('PASS' if not bad else 'RED'))
    return 0 if not bad else 1


if __name__ == '__main__':
    sys.exit(main())
