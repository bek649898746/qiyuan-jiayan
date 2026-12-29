#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""check_mid_unroll —— M4b 判据：已提升白名单循环 ×2 展开（独立位 128 · `--no-mid-unroll`）（2026-12-28 · 虾米）。

口径（施工表 v2 · M4b 小切片）：
  * 仅 K4v 已提升循环（`中端提前` 返 1）+ 无循环内 GVN 命中（`中端提同总==0`，防 GVN 标记重放串值）
    + 条件为即比融合 `有符号 i < 常量 N`（主形 1=32 位 / 5=64 位，N != INT_MIN）
    + 归纳变量在提升池（r8/r9）+ 体恰一次 +1 步 增减（且不在条件分支内）+ 体无其它写该槽 + 体节数 <= 96。
  * 发射形态（带尾）：`体; 体; 头: if (i < N-1) goto 体; if (i >= N) goto 出; 尾体;` ——
    成对条件保证两次体均有效（i<=N-2）；尾副本 0 或 1 次；覆盖零次/1 次/奇数/偶数/负界/负初值。
  * 不安全形态（非常量界 / 步 != +1 / 条件分支内增减 / 体过大 / 65 位 / 无符 / GVN 命中）→ 拒（保持原旋转循环，fail-closed）。
  * 开关：位 128（`--no-mid-unroll` / `QCC_MID_OFF=unroll`；`--no-mid-all` 含之）；`[IR-STATS] mid` 追加 ` unroll=%d/%d`。

探针（gcc -O0 金标准）：
  · 主探针：u64even(N=40) / u64odd(N=41) / u32odd(i=-9..7) / u32even(N=16) / uzero(i=5,N=0 零次) / uone(N=1) / utwo(N=2)
    / ubranch(体含 if/else，增减在分支外) / uinv(循环不变 n*3 + 展开) / udiv(展开体内常量除/余；--no-mid-magic idiv×promo×展开) / uneg(负字面量界 fail-closed)。
  · 负探针 SRC_NEG：nstep2(`i += 2`) / ncond(分支内 `i++`) / nvar(变量界 `i < n`) / uuns(无符) / ndown(`i > 0` 降序)
    / ngvn(循环内有 GVN 命中：中端提同总!=0 拒展开) → 全部拒（unroll=0/N；--no-mid-unroll == -O2；输出==gcc）。

断言：
  1. 主/负探针各档（-O0/-O1/-O2/-O2 --no-mid-unroll/-O2 --no-mid-all/QCC_MID_OFF=unroll）输出+rc == gcc；
  2. `-O2` mid 行含 `unroll=H/R` 且 H>0；`--no-mid-unroll` `unroll=0/..` 且 off 含 128；产物 O2 != O1、O2NO != O2、O2NO == QCC_MID_OFF=unroll、O2ALL == O1；
  3. 负探针 `-O2` `unroll=0/N` 且 N>0（拒计数）；输出 == gcc；
  4. `-c`：-O2 -c != -O1 -c；-O2 --no-mid-all -c == -O1 -c。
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

SRC_MAIN = r'''#include <stdio.h>
static long long u64even(void) {
    long long i, s = 0;
    for (i = 0; i < 40; i++) s += (i & 7);
    return s;
}
static long long u64odd(void) {
    long long i, s = 0;
    for (i = 0; i < 41; i++) s += (i * 3) - (i & 5);
    return s;
}
static int u32odd(void) {
    int i, s = 1;
    for (i = -9; i < 8; i++) s = (s + i * 3) ^ (s >> 1);
    return s;
}
static int u32even(int x) {
    int i, s = x;
    for (i = 0; i < 16; i++) s += (i ^ 3) * (i & 7);
    return s;
}
static int uzero(void) {
    int i, s = 77;
    for (i = 5; i < 0; i++) s += i;
    return s;
}
static int uone(void) {
    int i, s = 5;
    for (i = 0; i < 1; i++) s += i;
    return s;
}
static int utwo(void) {
    int i, s = 5;
    for (i = 0; i < 2; i++) s += i;
    return s;
}
static int ubranch(int x) {
    int i, s = x;
    for (i = 0; i < 16; i++) {
        s = (s + i * 3) ^ (s >> 1);
        if (s & 1) s += 7; else s -= 5;
    }
    return s;
}
static long long uinv(long long n) {
    long long i, s = 0;
    for (i = 0; i < 40; i++) s += (i & 7) + n * 3;
    return s;
}
static int udiv(void) {
    int i, s = 0;
    for (i = 0; i < 50; i++) s += i / 7 + i % 13;
    return s;
}
static int uneg(void) {
    int i, s = 0;
    for (i = -10; i < -3; i++) s += i * 3;
    return s;
}
int main(void) {
    printf("%lld %lld %d %d %d %d %d %d %lld %d %d\n", u64even(), u64odd(), u32odd(), u32even(12345),
           uzero(), uone(), utwo(), ubranch(12345), uinv(1000003LL), udiv(), uneg());
    return 0;
}
'''

SRC_NEG = r'''#include <stdio.h>
static int nstep2(void) {
    int i, s = 0;
    for (i = 0; i < 40; i += 2) s += i * 3;
    return s;
}
static int ncond(void) {
    int i, s = 0;
    for (i = 0; i < 40; i++) {
        if (i & 1) i++;
        s += i;
    }
    return s;
}
static int nvar(int n) {
    int i, s = 0;
    for (i = 0; i < n; i++) s += i;
    return s;
}
static unsigned uuns(void) {
    unsigned i, s = 0;
    for (i = 0; i < 40u; i++) s += i * 3u;
    return s;
}
static int ndown(void) {
    int i, s = 0;
    for (i = 40; i > 0; i--) s += i;
    return s;
}
static int ngvn(int n) {
    int i, s = 0;
    for (i = 0; i < 50; i++) {
        int a = (i + n) / 7;
        int b = (i + n) / 7;
        s += a + b + (i & 7);
    }
    return s;
}
int main(void) {
    printf("%d %d %d %u %d %d\n", nstep2(), ncond(), nvar(37), uuns(), ndown(), ngvn(12345));
    return 0;
}
'''


def clean_env():
    e = dict(os.environ)
    for k in (_QCGEN, 'QCC_DUMP', 'QCC_MID_OFF', 'QCC_IR_STATS', 'QCC_DBG_MID'):
        e.pop(k, None)
    e['QCC_RT_PATH'] = RT
    return e


def sha(p):
    return hashlib.sha256(open(p, 'rb').read()).hexdigest()[:12]


def mid_line(txt):
    for l in txt.splitlines():
        if '[IR-STATS] mid opt=' in l:
            return l.strip()
    return ''


def mid_field(line, name):
    m = re.search(r'\b' + name + r'=(\d+)/(\d+)', line or '')
    return (int(m.group(1)), int(m.group(2))) if m else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(REPO, 'qcc_zh_seed.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(REPO, a.cc)
    if not os.path.exists(cc):
        print('[SKIP] 缺编译器: %s' % cc)
        return 2
    w = tmp_dir('qcc_midunroll')
    env = clean_env()
    bad = []
    gx = os.path.join(w, 'gcc.exe')

    def gcc_expect(srcpath, tag):
        g = os.path.join(w, 'gcc_%s.exe' % tag)
        gr = subprocess.run(['gcc', '-O0', '-w', srcpath, '-o', g], capture_output=True, timeout=120)
        if gr.returncode != 0:
            return None
        return (subprocess.run([g], capture_output=True, timeout=30).stdout or b'').decode('utf-8', 'replace').strip()

    def run_set(label, code, extra_flags=None, must_change=True):
        sp = os.path.join(w, 'u_%s.c' % label)
        open(sp, 'w', encoding='ascii', newline='\n').write(code)
        gout = gcc_expect(sp, label)
        if gout is None:
            bad.append('%s gcc 编译失败' % label); return {}
        rows = {}
        cases = [('O0', ['-O0'], {}), ('O1', ['-O1'], {}),
                 ('O2', ['-O2'], {'QCC_IR_STATS': '1'}),
                 ('O2NOM', ['-O2', '--no-mid-magic'], {}),
                 ('O2NO', ['-O2', '--no-mid-unroll'], {'QCC_IR_STATS': '1'}),
                 ('O2ALL', ['-O2', '--no-mid-all'], {}),
                 ('O2ENV', ['-O2'], {'QCC_MID_OFF': 'unroll'})]
        for tag, flags, ex in cases:
            e = dict(env); e.update(ex)
            exe = os.path.join(w, 'u_%s_%s.exe' % (label, tag))
            rr = subprocess.run([cc] + flags + [sp, '-o', exe], capture_output=True, env=e, timeout=120)
            txt = ((rr.stdout or b'') + (rr.stderr or b'')).decode('utf-8', 'replace')
            if rr.returncode != 0 or not os.path.exists(exe):
                bad.append('%s/%s 编译 rc=%d %s' % (label, tag, rr.returncode, txt[-160:]))
                continue
            rt = subprocess.run([exe], capture_output=True, timeout=30)
            out = (rt.stdout or b'').decode('utf-8', 'replace').strip()
            rows[tag] = (rt.returncode, out, sha(exe), txt)
            if (rt.returncode, out) != (0, gout):
                bad.append('%s/%s 输出/rc != gcc: %r vs %r' % (label, tag, (rt.returncode, out), (0, gout)))
        if all(k in rows for k in ('O1', 'O2', 'O2NO', 'O2ALL', 'O2ENV')):
            h = {k: rows[k][2] for k in ('O1', 'O2', 'O2NO', 'O2ALL', 'O2ENV')}
            if must_change:
                if h['O2'] == h['O1']:
                    bad.append('%s: -O2 == -O1（展开未产生可见差）' % label)
                if h['O2NO'] == h['O2']:
                    bad.append('%s: -O2 --no-mid-unroll == -O2（关 unroll 无可见差）' % label)
            else:
                if h['O2NO'] != h['O2']:
                    bad.append('%s: 负探针 -O2 --no-mid-unroll != -O2（应全拒、默认关无差）' % label)
            if h['O2NO'] != h['O2ENV']:
                bad.append('%s: QCC_MID_OFF=unroll != --no-mid-unroll' % label)
            if h['O2ALL'] != h['O1']:
                bad.append('%s: -O2 --no-mid-all != -O1' % label)
            if 'O2NOM' in rows and must_change and rows['O2NOM'][2] == h['O2']:
                bad.append('%s: -O2 --no-mid-magic == -O2（无 magic 差）' % label)
        return rows

    rm = run_set('main', SRC_MAIN)
    rn = run_set('neg', SRC_NEG, must_change=False)
    # 主探针 -O2 unroll hit > 0；--no-mid-unroll unroll=0 && off=128
    if 'O2' in rm:
        ml = mid_line(rm['O2'][3])
        u = mid_field(ml, 'unroll')
        if not u or u[0] <= 0:
            bad.append('主探针 -O2 unroll 命中未 >0: %r (mid=%r)' % (u, ml[:220]))
    if 'O2NO' in rm:
        mn = mid_line(rm['O2NO'][3])
        un = mid_field(mn, 'unroll')
        if not un or un[0] != 0:
            bad.append('主探针 -O2 --no-mid-unroll unroll 应=0/..: %r (mid=%r)' % (un, mn[:220]))
        moff = re.search(r'\boff=(\d+)', mn)
        if not moff or (int(moff.group(1)) & 128) == 0:
            bad.append('主探针 --no-mid-unroll off 未含 128: %r' % mn[:160])
    if 'O2' in rn:
        ml = mid_line(rn['O2'][3])
        v = mid_field(ml, 'unroll')
        if not v or v[0] != 0 or v[1] <= 0:
            bad.append('负探针 -O2 unroll 应=0/N(N>0，拒): %r (mid=%r)' % (v, ml[:220]))
    # -c 模式
    objs = {}
    spm = os.path.join(w, 'u_main.c')
    for tag, flags in [('cO1', ['-O1']), ('cO2', ['-O2']), ('cO2ALL', ['-O2', '--no-mid-all'])]:
        obj = os.path.join(w, 'u_%s.o' % tag)
        rr = subprocess.run([cc, '-c', spm, '-o', obj] + flags, capture_output=True, env=env, timeout=120)
        if rr.returncode != 0 or not os.path.exists(obj):
            bad.append('-c %s rc=%d' % (tag, rr.returncode)); continue
        objs[tag] = sha(obj)
    if len(objs) == 3:
        if objs['cO2'] == objs['cO1']:
            bad.append('-c: -O2 对象 == -O1（展开未生效）')
        if objs['cO2ALL'] != objs['cO1']:
            bad.append('-c: -O2 --no-mid-all != -O1')
    print('[unroll] gcc=%r qcc=%r' % ('', {k: v[1] for k, v in rm.items()}))
    print('[unroll] -O2 mid: %s' % mid_line(rm.get('O2', (0, '', '', ''))[3])[:220])
    print('[unroll] -O2 --no-mid-unroll mid: %s' % mid_line(rm.get('O2NO', (0, '', '', ''))[3])[:220])
    print('[unroll] neg -O2 mid: %s' % mid_line(rn.get('O2', (0, '', '', ''))[3])[:220])
    print('[unroll] sha12: %s' % ' '.join('%s=%s' % (k, v[2]) for k, v in rm.items()))
    if bad:
        print('== M4b 已提升循环 ×2 展开 判据: FAIL ==')
        for b in bad:
            print('  - ' + b)
        return 1
    print('== M4b 已提升循环 ×2 展开 判据: PASS ==')
    return 0


if __name__ == '__main__':
    sys.exit(main())
