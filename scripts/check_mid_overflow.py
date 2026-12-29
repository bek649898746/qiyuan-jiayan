#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""check_mid_overflow —— N6 判据：混合宽度 / 溢出边界语义（2026-12-28 · 虾米）。

探针（全为无 UB 形态：unsigned 回绕合法；有符号边界用掩码/无符号直读，不触发有符号溢出/除零）：
  · `wrap_u`: `(int)(x + 0xFFFFFFFFu)`（无符号回绕）；
  · `mix_w`: 32/64 位与无符号混合乘、异或边界常量；
  · `bounds`: 0x7fffffff / (int)0x80000000u / 负数 分类；
  · `s64`: 64 位正负边界（`0x7FFFFFFFFFFFFFFFLL` / 算术移位）；
  · `div_ok`: 安全除数（b=5）的除/余与负被除数。
断言：
  · 各档（-O0/-O1/-O2/-O2 --no-mid-all）输出与 rc == gcc -O0；
  · 记录 `QCC_IR_STATS=1 -O2` 的 `[IR-STATS] mid`（hit/逐 pass；0 命中 = 正确拒绝/未覆盖形态）。
退出码: 0 = PASS / 1 = RED
"""
import argparse
import hashlib
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from qcc_codegen import ENV_VAR as _QCGEN  # noqa: E402
from qcc_tmp import tmp_dir  # noqa: E402

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RT = os.path.join(REPO, 'srclib', 'qcc_rt.c')
SRC = r'''#include <stdio.h>
unsigned int wrap_u(unsigned int x) {
    return x + 0xFFFFFFFFu;
}
int mix_w(int a, int b) {
    unsigned int u = (unsigned int)a * (unsigned int)b;
    return (int)(u ^ 0x7fffffffu);
}
int bounds(int x) {
    int r = 0;
    if (x == 0x7fffffff) r += 1;
    if ((unsigned int)x == 0x80000000u) r += 2;
    if (x < 0) r += 4;
    if (x == 0) r += 8;
    return r;
}
long long s64(long long x) {
    long long y = x - 0x7FFFFFFFFFFFFFFFLL;
    if (y < 0) y = (y ^ -1LL) & 0x7FFFFFFFFFFFFFFFLL;
    return (y >> 3) + (x & 0xFF);
}
int div_ok(int a, int b) {
    if (b == 0) return 0;
    return a / b + a % b;
}
int main(void) {
    printf("OVF %u %d %d %d %d %d %d\n",
        wrap_u(5u), mix_w(7, 9), bounds(0x7fffffff), bounds((int)0x80000000u),
        bounds(-3), (int)(s64(12345LL) & 0xFFFFFFLL), div_ok(-17, 5));
    return 0;
}
'''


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
    w = tmp_dir('qcc_midovf')
    src = os.path.join(w, 'mid_overflow.c')
    open(src, 'w', encoding='ascii', newline='\n').write(SRC)
    env = clean_env()
    bad = []
    gx = os.path.join(w, 'gcc.exe')
    r = subprocess.run(['gcc', '-O0', '-w', src, '-o', gx], capture_output=True, timeout=120)
    if r.returncode != 0:
        print('[SKIP] gcc 不可用: %s' % (r.stderr or b'')[:120]); return 2
    gr = subprocess.run([gx], capture_output=True, timeout=30)
    gout = (gr.stdout or b'').decode('utf-8', 'replace').strip()
    outs = {}
    mid_lines = {}
    shas = {}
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
        shas[tag] = hashlib.sha256(open(exe, 'rb').read()).hexdigest()[:12]
    print('[ovf] gcc=%r qcc=%r' % (gout, {k: v[1] for k, v in outs.items()}))
    print('[ovf] -O2 mid: %s' % (mid_lines.get('O2', [''])[0][:160] if mid_lines.get('O2') else '(none)'))
    print('[ovf] sha12: %s' % ' '.join('%s=%s' % (k, v) for k, v in shas.items()))
    if bad:
        print('== N6 overflow 判据: FAIL ==')
        for b in bad:
            print('  - ' + b)
        return 1
    print('== N6 overflow 判据: PASS ==')
    return 0


if __name__ == '__main__':
    sys.exit(main())
