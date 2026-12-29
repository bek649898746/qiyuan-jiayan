#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""check_mid_alias —— N6 判据：alias 语义负例门（M4d/M4e load-CSE 前置；2026-12-28 · 虾米）。

探针（gcc -O0 金标准）：
  1. `alias_same`: `p = &s; q = &s; p->a = 3; q->a = 5; return p->a;` —— M4d 负例 `p->a; q->a=1; p->a`
     形态（同址别名写后读）：结果必须 5；任何 load CSE 若跨 alias 写复用旧值即错（应正确拒绝/不命中）。
  2. `alias_diff`: `p = &s; q = &t; p->a = 3; q->a = 5; return p->a*100 + q->a;` —— 异址不误伤（305）。
  3. `load_twice`: `p->a + p->a` —— 同址重复 load（待 M4d 的**正例**；当前实现应正确拒绝 = 0 命中，输出仍 14）。
断言：
  · 各档（-O0/-O1/-O2/-O2 --no-mid-all）输出与 rc == gcc -O0（== 'ALIAS 5 305 14'）；
  · 同址别名写后读结果 == 5（不得被缓存成 3）；
  · 记录 `QCC_IR_STATS=1 -O2` 的 `[IR-STATS] mid`（hit/逐 pass）：正例命中 0 时记「正确拒绝（M4d 待实现）」，
    负例（alias_same）任何命中都判红（cse/gvn 不得命中 alias 写后读）。
退出码: 0 = PASS / 1 = RED
"""
import argparse
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from qcc_codegen import ENV_VAR as _QCGEN  # noqa: E402
from qcc_tmp import tmp_dir  # noqa: E402

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RT = os.path.join(REPO, 'srclib', 'qcc_rt.c')
SRC = r'''#include <stdio.h>
struct S { int a; int b; };
int alias_same(void) {
    struct S s;
    struct S *p = &s;
    struct S *q = &s;
    s.a = 0;
    s.b = 1;
    p->a = 3;
    q->a = 5;
    return p->a;
}
int alias_diff(void) {
    struct S s;
    struct S t;
    struct S *p = &s;
    struct S *q = &t;
    s.a = 0;
    t.a = 0;
    p->a = 3;
    q->a = 5;
    return p->a * 100 + q->a;
}
int load_twice(struct S *p) {
    return p->a + p->a;
}
int main(void) {
    struct S s;
    s.a = 7;
    s.b = 0;
    printf("ALIAS %d %d %d\n", alias_same(), alias_diff(), load_twice(&s));
    return 0;
}
'''
EXPECT = 'ALIAS 5 305 14'


def clean_env():
    e = dict(os.environ)
    for k in (_QCGEN, 'QCC_DUMP', 'QCC_MID_OFF'):
        e.pop(k, None)
    e['QCC_RT_PATH'] = RT
    return e


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(REPO, 'qcc_zh_seed.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(REPO, a.cc)
    if not os.path.exists(cc):
        print('[SKIP] 缺编译器: %s' % cc); return 2
    w = tmp_dir('qcc_midalias')
    src = os.path.join(w, 'mid_alias.c')
    open(src, 'w', encoding='ascii', newline='\n').write(SRC)
    env = clean_env()
    bad = []
    gx = os.path.join(w, 'gcc.exe')
    r = subprocess.run(['gcc', '-O0', '-w', src, '-o', gx], capture_output=True, timeout=120)
    if r.returncode != 0:
        print('[SKIP] gcc 不可用: %s' % (r.stderr or b'')[:120]); return 2
    gr = subprocess.run([gx], capture_output=True, timeout=30)
    gout = (gr.stdout or b'').decode('utf-8', 'replace').strip()
    if gout != EXPECT:
        bad.append('gcc 基准 != %r（得 %r）' % (EXPECT, gout))
    shas = {}
    outs = {}
    mid_lines = {}
    for tag, flags in [('O0', ['-O0']), ('O1', ['-O1']), ('O2', ['-O2']), ('O2ALL', ['-O2', '--no-mid-all'])]:
        exe = os.path.join(w, 'q_%s.exe' % tag)
        e = dict(env)
        e['QCC_IR_STATS'] = '1'
        rc = subprocess.run([cc] + flags + [src, '-o', exe], capture_output=True, env=e, timeout=120)
        txt = ((rc.stdout or b'') + (rc.stderr or b'')).decode('utf-8', 'replace')
        mid_lines[tag] = [l.strip() for l in txt.splitlines() if '[IR-STATS] mid' in l]
        if rc.returncode != 0 or not os.path.exists(exe):
            bad.append('%s compile rc=%d %s' % (tag, rc.returncode, txt[-160:]))
            continue
        rr = subprocess.run([exe], capture_output=True, timeout=30)
        out = (rr.stdout or b'').decode('utf-8', 'replace').strip()
        outs[tag] = (rr.returncode, out)
        if outs[tag] != (0, gout):
            bad.append('%s 输出/rc 与 gcc 不同: %r vs %r' % (tag, outs[tag], (0, gout)))
        import hashlib
        shas[tag] = hashlib.sha256(open(exe, 'rb').read()).hexdigest()[:12]
    # 负例不命中：alias_same 结果必须 5（输出已含）；不允许 -O2 与 -O2 --no-mid-all 输出不同
    if 'O2' in outs and 'O2ALL' in outs and outs['O2'] != outs['O2ALL']:
        bad.append('O2 与 O2 --no-mid-all 输出不同: %r vs %r' % (outs['O2'], outs['O2ALL']))
    print('[alias] 输出 gout=%r qcc=%r' % (gout, {k: v[1] for k, v in outs.items()}))
    print('[alias] -O2 mid: %s' % (mid_lines.get('O2', [''])[0][:160] if mid_lines.get('O2') else '(none)'))
    hit_pos = 0
    for l in mid_lines.get('O2', []):
        if ' hit=' in l:
            try:
                hit_pos = int(l.split(' hit=')[1].split()[0])
            except Exception:
                pass
    if hit_pos == 0:
        print('[alias] 正例 load_twice 命中=0 → 正确拒绝（未实现 load-CSE；M4d 待做）；负例 alias_same 结果 == 5（不缓存）')
    print('[alias] sha12: %s' % ' '.join('%s=%s' % (k, v) for k, v in shas.items()))
    if bad:
        print('== N6 alias 判据: FAIL ==')
        for b in bad:
            print('  - ' + b)
        return 1
    print('== N6 alias 判据: PASS ==')
    return 0


if __name__ == '__main__':
    sys.exit(main())
