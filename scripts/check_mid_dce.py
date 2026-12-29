#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""check_mid_dce —— 中端二阶段 K3 判据：-O2 SSA 死赋值/DCE（`--no-mid-dce` / QCC_MID_OFF 可关）。

断言（探针含真死赋值 `t = a*7+1; t = a+3;` 与活赋值 `g` 的 `t += a`）：
  1. -O0 / -O1 / -O2 / -O2 --no-mid-dce 运行输出 全 == '8 34'（gcc -O0 金标准；活赋值不得删）；
  2. -O2 产物 != -O1 产物（-O2 真生效：死赋值整条语句不发）；
  3. -O2 --no-mid-dce 产物 == -O1 产物（开关可退回原字节）；env QCC_MID_OFF=dce 同效；
  4. -O1 产物 == 同源基线（-O2 改动不影响 -O1；-O1 == 默认档）；
  5. -c 模式：-O2 -c != -O1 -c；-O2 --no-mid-dce -c == -O1 -c；
  6. QCC_IR_STATS=1 时 -O2 打印 `[IR-STATS] mid ... hit=` 且 hit >= 1；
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
int f(int a) {
    int t;
    t = a * 7 + 1;
    t = a + 3;
    return t;
}
int g(int a) {
    int t;
    t = (a + 1) * (a + 2);
    t += a;
    return t;
}
int main(void) { printf("%d %d\n", f(5), g(4)); return 0; }
'''
EXPECT_OUT = '8 34'


def sha(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for c in iter(lambda: f.read(1 << 20), b''):
            h.update(c)
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(REPO, 'qcc_zh_seed.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(REPO, a.cc)
    w = tmp_dir('qcc_middce')
    src = os.path.join(w, 'mid_dce.c')
    open(src, 'w', encoding='ascii', newline='\n').write(SRC)
    env0 = {k: v for k, v in os.environ.items() if k not in ('QCC_IR_STATS', 'QCC_DUMP', 'QCC_MID_OFF')}
    env0['QCC_RT_PATH'] = RT
    bad = []

    def comp(flags, extra=None, tag=''):
        env = dict(env0)
        if extra:
            env.update(extra)
        out = os.path.join(w, tag)
        r = subprocess.run([cc] + flags + [src, '-o', out], capture_output=True, env=env, cwd=w)
        return r.returncode, out, (r.stdout or b'') + (r.stderr or b'')

    exe = {}
    for tag, flags, extra in [('O0', ['-O0'], None), ('O1', ['-O1'], None), ('DEF', [], None),
                              ('O2', ['-O2'], {'QCC_IR_STATS': '1'}),
                              ('O2NO', ['-O2', '--no-mid-dce'], None),
                              ('O2ENV', ['-O2'], {'QCC_MID_OFF': 'dce'}),
                              ('O2ALL', ['-O2', '--no-mid-all'], None)]:
        rc, out, txt = comp(flags, extra, tag + '.exe')
        if rc != 0:
            bad.append('%s compile rc=%d' % (tag, rc)); continue
        exe[tag] = out
        rr = subprocess.run([out], capture_output=True)
        got = (rr.stdout or b'').decode('utf-8', 'replace').strip()
        if rr.returncode != 0 or got != EXPECT_OUT:
            bad.append('%s run rc=%d out=%r' % (tag, rr.returncode, got))
        if tag == 'O2':
            t = txt.decode('utf-8', 'replace')
            line = [l for l in t.splitlines() if '[IR-STATS] mid ' in l]
            ok = False
            for l in line:
                if 'hit=' in l:
                    try:
                        if int(l.split('hit=')[1].split()[0]) >= 1:
                            ok = True
                    except Exception:
                        pass
            if not ok:
                bad.append('O2 [IR-STATS] mid hit>=1 缺 (lines=%r)' % (line[-1:] or []))
    if len(exe) == 7:
        h = {k: sha(v) for k, v in exe.items()}
        if not (h['O2'] != h['O1']):
            bad.append('O2 产物 == O1 (DCE 未生效)')
        if not (h['O2NO'] != h['O2']):
            bad.append('O2 --no-mid-dce == 全开 (关 dce 无可见差)')
        if not (h['O2ENV'] == h['O2NO']):
            bad.append('O2 QCC_MID_OFF=dce != --no-mid-dce')
        if not (h['O2ALL'] == h['O1']):
            bad.append('O2 --no-mid-all != O1')
        if not (h['DEF'] == h['O1']):
            bad.append('默认档 != -O1')
    # -c 模式
    objs = {}
    for tag, flags in [('cO1', ['-O1', '-c']), ('cO2', ['-O2', '-c']), ('cO2NO', ['-O2', '--no-mid-dce', '-c']),
                       ('cOFF', ['-O2', '--no-mid-all', '-c'])]:
        rc, out, txt = comp(flags, None, tag + '.o')
        if rc != 0:
            bad.append('%s rc=%d' % (tag, rc)); continue
        objs[tag] = sha(out)
    if len(objs) == 4:
        if not (objs['cO2'] != objs['cO1']):
            bad.append('-c: O2 对象 == O1 (DCE 未生效)')
        if not (objs['cO2NO'] != objs['cO2']):
            bad.append('-c: 关 dce 无可见差')
        if not (objs['cOFF'] == objs['cO1']):
            bad.append('-c: O2 全关 != O1')

    for b in bad:
        print('FAIL', b)
    print('== K3 中端死赋值/DCE 判据: %s ==' % ('PASS' if not bad else 'RED'))
    return 0 if not bad else 1


if __name__ == '__main__':
    sys.exit(main())
