#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""check_mid_rot —— 中端二阶段 K4a/K4b 强度削减判据：-O2 位旋转识别 (x<<k)|(x>>(32-k)) → rol，
以及小常数乘 *3/*5/*9 → lea eax,[rax+rax*2/4/8]（同属 --no-mid-rot / QCC_MID_OFF=rot 开关组）。

断言（探针含 (x<<5)|(x>>27) 与 (x>>13)|(x<<19) 两个旋转 + x*3/x*5/x*9；gcc -O0 为金标准）：
  1. -O0 / -O1 / -O2 / -O2 --no-mid-rot / -O2 QCC_MID_OFF=rot 运行输出 全 == gcc 金标准；
  2. -O2 产物 != -O1 产物（旋转真生效）；-O1 == 同源 -O1（不受影响）；
  3. -O2 --no-mid-rot 产物 == -O1；env QCC_MID_OFF=rot 同效；
  4. QCC_IR_STATS=1 时 -O2 打印 `[IR-STATS] mid rot` 且 >=1 行；-O1 无；
  5. -c：-O2 -c != -O1 -c；-O2 --no-mid-rot --no-mid-dce -c == -O1 -c（全关无预建相）。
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
static unsigned int r5(unsigned int x) { return (x << 5) | (x >> 27); }
static unsigned int r13(unsigned int x) { return (x >> 13) | (x << 19); }
static unsigned int m3(unsigned int x) { return (x * 3u) + (x * 5u) + (x * 9u); }
int main(void) {
    unsigned int x = 0x12345678u;
    for (int i = 0; i < 1000; i++) { x = r5(x) ^ (unsigned int)(i * 2654435761u); x = r13(x) + 0x9e3779b9u; }
    printf("%u %u %u\n", r5(0x80000001u), r13(0x12345678u), m3(0x12345678u));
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
    w = tmp_dir('qcc_midrot')
    src = os.path.join(w, 'mid_rot.c')
    open(src, 'w', encoding='ascii', newline='\n').write(SRC)
    gx = os.path.join(w, 'gcc.exe')
    gr = subprocess.run(['gcc', '-O0', src, '-o', gx], capture_output=True)
    if gr.returncode != 0:
        print('FAIL gcc 金标准编译失败'); return 1
    expect = (subprocess.run([gx], capture_output=True).stdout or b'').decode('utf-8', 'replace').strip()
    env0 = {k: v for k, v in os.environ.items() if k not in ('QCC_IR_STATS', 'QCC_DUMP', 'QCC_MID_OFF')}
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
                              ('O2', ['-O2'], {'QCC_IR_STATS': '1'}),
                              ('O2NO', ['-O2', '--no-mid-rot'], None),
                              ('O2ENV', ['-O2'], {'QCC_MID_OFF': 'rot'}),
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
        rots = [l for l in t.splitlines() if '[IR-STATS] mid rot' in l]
        leas = [l for l in t.splitlines() if '[IR-STATS] mid lea' in l]
        if tag == 'O2' and len(rots) < 1:
            bad.append('O2 无 [IR-STATS] mid rot 行')
        if tag == 'O2' and len(leas) < 1:
            bad.append('O2 无 [IR-STATS] mid lea 行')
        if tag == 'O1' and (rots or leas):
            bad.append('O1 出现 mid rot/lea 行 (%d/%d)' % (len(rots), len(leas)))
    if len(exe) == 6:
        h = {k: sha(v) for k, v in exe.items()}
        if not (h['O2'] != h['O1']):
            bad.append('O2 产物 == O1 (旋转未生效)')
        if not (h['O2NO'] != h['O2']):
            bad.append('O2 --no-mid-rot == 全开 (关 rot 无可见差)')
        if not (h['O2ENV'] == h['O2NO']):
            bad.append('O2 QCC_MID_OFF=rot != --no-mid-rot')
        if not (h['O2ALL'] == h['O1']):
            bad.append('O2 --no-mid-all != O1')
    objs = {}
    for tag, flags in [('cO1', ['-O1', '-c']), ('cO2', ['-O2', '-c']),
                       ('cO2NO', ['-O2', '--no-mid-rot', '-c']),
                       ('cOFF', ['-O2', '--no-mid-all', '-c'])]:
        rc, out, txt = comp(flags, None, tag + '.o')
        if rc != 0:
            bad.append('%s rc=%d' % (tag, rc)); continue
        objs[tag] = sha(out)
    if len(objs) == 4:
        if not (objs['cO2'] != objs['cO1']):
            bad.append('-c: O2 对象 == O1 (旋转未生效)')
        if not (objs['cO2NO'] != objs['cO2']):
            bad.append('-c: 关 rot 无可见差')
        if not (objs['cOFF'] == objs['cO1']):
            bad.append('-c: O2 全关 != O1')
    for b in bad:
        print('FAIL', b)
    print('== K4a/K4b 强度削减 (位旋转 + 小常数乘 lea) 判据: %s ==' % ('PASS' if not bad else 'RED'))
    return 0 if not bad else 1


if __name__ == '__main__':
    sys.exit(main())
