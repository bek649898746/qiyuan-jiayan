#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""check_mid_gvn —— 中端二阶段 K5 GVN 判据（-O2 发射期；位 4 gvn）。

探针含 8/32 位循环，覆盖同语句重复与跨语句重复（段内写失效分块）：
  · g8: `t = (i * 3 + n) + (i * 3 + n)`（n 只读 → LICM hoist；`i*3+n` 重复 2 次 → GVN 存/取）；
  · g4: `t = ((i ^ 5) * 7) + ((i ^ 5) * 7)`（32 位版本）；
  · gts: `a = i*7+n; b = i*7+n;`（跨语句同表达式 → 段内写失效分块：a 存首、b 取）；
  · gcut: `a = i*9+n; i = i + 1; b = i*9+n;`（中间写依赖槽 i → 失效不得复用，输出仍 == gcc）；
  · gif: `if (i & 1) s += (i*5+n)+(i*5+n); else s += (i*6+n)+(i*6+n);`（if then/else 分支块独立段 GVN，各 1 对）。
  · gpre: `if (i & 1) s += i*13+n; else s ^= i*13+n;`（K5d if-PRE：两分支各出现一次共享纯整式，条件前预计算到 r11）。
  · gpre4: 32 位版本 `if (i & 1) s += i^n; else s ^= i^n;`（32 位乘/加带溢出标志，纯位运算走通）；
  · gdom: `a = i*17+n; b = i*17+n; if (i&1) s += i*17+n; else s ^= i*17+n; s += i*17+n;`（K5e 支配点跨段复用：
    if 前段存首驻留 r11，两分支共享式同驻留 -> 不重复预计算，分支内直接取；K5g 汇合后保留驻留，if 后同式直接取）；
  · gmulti: `a=b=i*7+n; s+=a+b; c=d=i*5+n; s+=c+d+(i&7);`（K5f 单寄存器多等价类线性扫描：
    先后两个等价类各自存首/取，单 r11 按 Belady 替换；日志 `[MID] gvn multi`）；
  · gsame: `s += ((i*7+n)+(i*7+n)) + ((i*5+n)+(i*5+n));`（K5h 候选按发序排序，同句多等价类
    按实际发射序各自存首/取；旧行为同句只处理首候选所属类时整句都不优化）。
  · gun: `s += (n & ~i) + (n & ~i);`（K5k 同树补一元 非/位非：纯整/依集/预查/标查 均已支持一元，
    同树缺一元 ⟹ 含 ~ 的纯整式永不匹配；gun 单独编译断言 -O2 有 [MID] gvn 存/取 且关 gvn 有可见差）。
  · gun2: `a = ~i; b = ~i;`（K5l 收一元根候选：收2 只收二元根 ⟹ `~i` 自身跨语句重复永不候选；
    补收 非/位非 根候选后单独编译断言 -O2 有 [MID] gvn 存/取 且关 gvn 有可见差）。
gcc -O0 为金标准。

断言：
  1. -O0 / -O1 / -O2 / -O2 --no-mid-gvn / -O2 QCC_MID_OFF=gvn / -O2 --no-mid-all 运行输出 == gcc；
  2. -O2 产物 != -O1；--no-mid-gvn 与 -O2 有可见差且 == QCC_MID_OFF=gvn；--no-mid-all == -O1；
  3. QCC_DBG_MID=1：-O2 有 `[MID] gvn 存` 与 `[MID] gvn 取` 行各 >=5（g8/g4/gts/gif-then/gif-else）；
     -O2 有 `[MID] gvn pre 标` 与 `[MID] gvn pre 存` 行（gpre/gpre4 if-PRE），有 `[MID] gvn dom 复` 行（gdom 复用前段驻留），
     且有 `[MID] gvn multi` 行（gmulti 多等价类）；-O1 / --no-mid-gvn 无 `gvn` 行；
  4. -c：-O2 -c != -O1 -c；-O2 --no-mid-all -c == -O1 -c。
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
static long long g8(long long n) {
    long long i, s = 0;
    for (i = 0; i < 300; i++) {
        long long t = (i * 3 + n) + (i * 3 + n);
        s += t + (i & 7);
    }
    return s;
}
static int g4(int n) {
    int i, s = 0;
    for (i = 0; i < 300; i++) {
        int t = ((i ^ 5) * 7) + ((i ^ 5) * 7);
        s += t + (i & 3) + n;
    }
    return s;
}
static long long gts(long long n) {
    long long i, s = 0;
    for (i = 0; i < 300; i++) {
        long long a = i * 7 + n;
        long long b = i * 7 + n;
        s += a + b + (i & 7);
    }
    return s;
}
static long long gcut(long long n) {
    long long i, s = 0;
    for (i = 0; i < 100; i++) {
        long long a = i * 9 + n;
        i = i + 1;
        long long b = i * 9 + n;
        s += a + b;
    }
    return s;
}
static long long gif(long long n) {
    long long i, s = 0;
    for (i = 0; i < 300; i++) {
        if (i & 1) {
            s += (i * 5 + n) + (i * 5 + n);
        } else {
            s += (i * 6 + n) + (i * 6 + n);
        }
    }
    return s;
}
static long long gpre(long long n) {
    long long i, s = 0;
    for (i = 0; i < 300; i++) {
        if (i & 1) {
            s += i * 13 + n;
        } else {
            s ^= i * 13 + n;
        }
    }
    return s;
}
static int gpre4(int n) {
    int i, s = 0;
    for (i = 0; i < 300; i++) {
        if (i & 1) {
            s += i ^ n;
        } else {
            s ^= i ^ n;
        }
    }
    return s;
}
static long long gdom(long long n) {
    long long i, s = 0;
    for (i = 0; i < 300; i++) {
        long long a = i * 17 + n;
        long long b = i * 17 + n;
        if (i & 1) {
            s += i * 17 + n;
        } else {
            s ^= i * 17 + n;
        }
        s += i * 17 + n;
        s += a ^ b;
    }
    return s;
}
static long long gmulti(long long n) {
    long long i, s = 0;
    for (i = 0; i < 300; i++) {
        long long a = i * 7 + n;
        long long b = i * 7 + n;
        s += a + b;
        long long c = i * 5 + n;
        long long d = i * 5 + n;
        s += c + d + (i & 7);
    }
    return s;
}
static long long gsame(long long n) {
    long long i, s = 0;
    for (i = 0; i < 300; i++) {
        s += ((i * 7 + n) + (i * 7 + n)) + ((i * 5 + n) + (i * 5 + n));
    }
    return s;
}
static long long gun(long long n) {
    long long i, s = 0;
    for (i = 0; i < 300; i++) {
        s += (n & ~i) + (n & ~i);
    }
    return s;
}
int main(void) {
    printf("%lld %d %lld %lld %lld %lld %d %lld %lld %lld %lld\n", g8(1000003LL), g4(999), gts(7), gcut(11), gif(13), gpre(17), gpre4(23), gdom(29), gmulti(31), gsame(37), gun(41));
    return 0;
}
'''


SRC_UN = r'''
#include <stdio.h>
static long long gun(long long n) {
    long long i, s = 0;
    for (i = 0; i < 300; i++) {
        s += (n & ~i) + (n & ~i);
    }
    return s;
}
int main(void) {
    printf("%lld\n", gun(41));
    return 0;
}
'''

SRC_U2 = r'''
#include <stdio.h>
static long long gun2(long long n) {
    long long i, s = 0;
    for (i = 0; i < 300; i++) {
        long long a = ~i;
        long long b = ~i;
        s += a + b + (n & 7);
    }
    return s;
}
int main(void) {
    printf("%lld\n", gun2(1000003LL));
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
    w = tmp_dir('qcc_midgvn')
    src = os.path.join(w, 'mid_gvn.c')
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

    for tag, flags, extra in [('O0', ['-O0'], None), ('O1', ['-O1'], {'QCC_DBG_MID': '1'}),
                              ('O2', ['-O2'], {'QCC_DBG_MID': '1'}),
                              ('O2NO', ['-O2', '--no-mid-gvn'], {'QCC_DBG_MID': '1'}),
                              ('O2ENV', ['-O2'], {'QCC_MID_OFF': 'gvn'}),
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
        sts = [l for l in lines if '[MID] gvn 存' in l]
        gts = [l for l in lines if '[MID] gvn 取' in l]
        pre = [l for l in lines if '[MID] gvn pre ' in l]
        preb = [l for l in lines if '[MID] gvn pre 标' in l]
        pres = [l for l in lines if '[MID] gvn pre 存' in l]
        dom = [l for l in lines if '[MID] gvn dom ' in l]
        hui = [l for l in lines if '[MID] gvn dom 汇' in l]
        multi = [l for l in lines if '[MID] gvn multi' in l]
        if tag == 'O2':
            if len(sts) < 5:
                bad.append('O2 [MID] gvn 存 行 <5 (g8/g4/gts/gif-then/gif-else 应各一): %d' % len(sts))
            if len(gts) < 5:
                bad.append('O2 [MID] gvn 取 行 <5: %d' % len(gts))
            if len(preb) < 4:
                bad.append('O2 [MID] gvn pre 标 行 <4 (gpre/gpre4 if-PRE 两相应各标): %d' % len(preb))
            if len(pres) < 4:
                bad.append('O2 [MID] gvn pre 存 行 <4 (gpre/gpre4 if-PRE 两相应各预计算): %d' % len(pres))
            if len(dom) < 2:
                bad.append('O2 [MID] gvn dom 行 <2 (gdom 复用前段驻留 两相应各一): %d' % len(dom))
            if len(hui) < 2:
                bad.append('O2 [MID] gvn dom 汇 行 <2 (gdom 汇合后保留驻留 两相应各一): %d' % len(hui))
            if len(multi) < 4:
                bad.append('O2 [MID] gvn multi 行 <4 (gmulti 跨句 + gsame 同句多类 两相应各一): %d' % len(multi))
        if tag == 'O1' and (sts or gts or pre or dom or multi):
            bad.append('O1 出现 gvn 行 (%d/%d/%d/%d/%d)' % (len(sts), len(gts), len(pre), len(dom), len(multi)))
        if tag == 'O2NO' and (sts or gts or pre or dom or multi):
            bad.append('O2 --no-mid-gvn 出现 gvn 行 (%d/%d/%d/%d/%d)' % (len(sts), len(gts), len(pre), len(dom), len(multi)))
    if len(exe) == 6:
        h = {k: sha(v) for k, v in exe.items()}
        if not (h['O2'] != h['O1']):
            bad.append('O2 产物 == O1 (GVN 未生效)')
        if not (h['O2NO'] != h['O2']):
            bad.append('O2 --no-mid-gvn == 全开 (关 gvn 无可见差)')
        if not (h['O2ENV'] == h['O2NO']):
            bad.append('O2 QCC_MID_OFF=gvn != --no-mid-gvn')
        if not (h['O2ALL'] == h['O1']):
            bad.append('O2 --no-mid-all != O1')
    # K5k: gun 单独编译 —— 只含 一元位非子树 的重复纯整式; 断言必须真 GVN (旧行为 0 命中)
    src_un = os.path.join(w, 'mid_gvn_un.c')
    open(src_un, 'w', encoding='ascii', newline='\n').write(SRC_UN)
    gxun = os.path.join(w, 'gcc_un.exe')
    grun = subprocess.run(['gcc', '-O0', src_un, '-o', gxun], capture_output=True)
    if grun.returncode != 0:
        print('FAIL gcc 金标准(gun)编译失败'); return 1
    expect_un = (subprocess.run([gxun], capture_output=True).stdout or b'').decode('utf-8', 'replace').strip()
    exe_un = {}
    for tag, flags, extra in [('O1un', ['-O1'], {'QCC_DBG_MID': '1'}),
                              ('O2un', ['-O2'], {'QCC_DBG_MID': '1'}),
                              ('O2NOun', ['-O2', '--no-mid-gvn'], {'QCC_DBG_MID': '1'})]:
        env = dict(env0)
        env.update(extra)
        out = os.path.join(w, tag + '.exe')
        r = subprocess.run([cc] + flags + [src_un, '-o', out], capture_output=True, env=env, cwd=w)
        if r.returncode != 0:
            bad.append('%s compile rc=%d' % (tag, r.returncode)); continue
        exe_un[tag] = out
        rr = subprocess.run([out], capture_output=True)
        got = (rr.stdout or b'').decode('utf-8', 'replace').strip()
        if rr.returncode != 0 or got != expect_un:
            bad.append('%s run rc=%d out=%r != %r' % (tag, rr.returncode, got, expect_un))
        t = ((r.stdout or b'') + (r.stderr or b'')).decode('utf-8', 'replace')
        u_sts = [l for l in t.splitlines() if '[MID] gvn 存' in l]
        u_gts = [l for l in t.splitlines() if '[MID] gvn 取' in l]
        if tag == 'O2un':
            if len(u_sts) < 1:
                bad.append('O2un [MID] gvn 存 行 <1 (gun 一元子树同树应匹配存首): %d' % len(u_sts))
            if len(u_gts) < 1:
                bad.append('O2un [MID] gvn 取 行 <1 (gun 一元子树同树应匹配取): %d' % len(u_gts))
        if tag == 'O1un' and (u_sts or u_gts):
            bad.append('O1un 出现 gvn 行 (%d/%d)' % (len(u_sts), len(u_gts)))
        if tag == 'O2NOun' and (u_sts or u_gts):
            bad.append('O2NOun 出现 gvn 行 (%d/%d)' % (len(u_sts), len(u_gts)))
    if len(exe_un) == 3:
        h_un = {k: sha(v) for k, v in exe_un.items()}
        if not (h_un['O2un'] != h_un['O2NOun']):
            bad.append('gun: -O2 == -O2 --no-mid-gvn (一元同树 GVN 未生效)')
    # K5l: gun2 单独编译 —— 一元根 `~i` 跨语句重复; 断言必须真 GVN (旧行为 0 候选)
    src_u2 = os.path.join(w, 'mid_gvn_u2.c')
    open(src_u2, 'w', encoding='ascii', newline='\n').write(SRC_U2)
    gxu2 = os.path.join(w, 'gcc_u2.exe')
    gru2 = subprocess.run(['gcc', '-O0', src_u2, '-o', gxu2], capture_output=True)
    if gru2.returncode != 0:
        print('FAIL gcc 金标准(gun2)编译失败'); return 1
    expect_u2 = (subprocess.run([gxu2], capture_output=True).stdout or b'').decode('utf-8', 'replace').strip()
    exe_u2 = {}
    for tag, flags, extra in [('O1u2', ['-O1'], {'QCC_DBG_MID': '1'}),
                              ('O2u2', ['-O2'], {'QCC_DBG_MID': '1'}),
                              ('O2NOu2', ['-O2', '--no-mid-gvn'], {'QCC_DBG_MID': '1'})]:
        env = dict(env0)
        env.update(extra)
        out = os.path.join(w, tag + '.exe')
        r = subprocess.run([cc] + flags + [src_u2, '-o', out], capture_output=True, env=env, cwd=w)
        if r.returncode != 0:
            bad.append('%s compile rc=%d' % (tag, r.returncode)); continue
        exe_u2[tag] = out
        rr = subprocess.run([out], capture_output=True)
        got = (rr.stdout or b'').decode('utf-8', 'replace').strip()
        if rr.returncode != 0 or got != expect_u2:
            bad.append('%s run rc=%d out=%r != %r' % (tag, rr.returncode, got, expect_u2))
        t = ((r.stdout or b'') + (r.stderr or b'')).decode('utf-8', 'replace')
        u_sts = [l for l in t.splitlines() if '[MID] gvn 存' in l]
        u_gts = [l for l in t.splitlines() if '[MID] gvn 取' in l]
        if tag == 'O2u2':
            if len(u_sts) < 1:
                bad.append('O2u2 [MID] gvn 存 行 <1 (gun2 一元根候选应匹配存首): %d' % len(u_sts))
            if len(u_gts) < 1:
                bad.append('O2u2 [MID] gvn 取 行 <1 (gun2 一元根候选应匹配取): %d' % len(u_gts))
        if tag == 'O1u2' and (u_sts or u_gts):
            bad.append('O1u2 出现 gvn 行 (%d/%d)' % (len(u_sts), len(u_gts)))
        if tag == 'O2NOu2' and (u_sts or u_gts):
            bad.append('O2NOu2 出现 gvn 行 (%d/%d)' % (len(u_sts), len(u_gts)))
    if len(exe_u2) == 3:
        h_u2 = {k: sha(v) for k, v in exe_u2.items()}
        if not (h_u2['O2u2'] != h_u2['O2NOu2']):
            bad.append('gun2: -O2 == -O2 --no-mid-gvn (一元根候选 GVN 未生效)')
    objs = {}
    for tag, flags in [('cO1', ['-O1', '-c']), ('cO2', ['-O2', '-c']),
                       ('cOFF', ['-O2', '--no-mid-all', '-c'])]:
        rc, out, txt = comp(flags, None, tag + '.o')
        if rc != 0:
            bad.append('%s rc=%d' % (tag, rc)); continue
        objs[tag] = sha(out)
    if len(objs) == 3:
        if not (objs['cO2'] != objs['cO1']):
            bad.append('-c: O2 对象 == O1 (GVN 未生效)')
        if not (objs['cOFF'] == objs['cO1']):
            bad.append('-c: O2 全关 != O1')
    for b in bad:
        print('FAIL', b)
    print('== K5 GVN (语句内/跨语句/分支块/if-PRE/支配点跨段复用/汇合保留/多等价类/发序同句多类 纯整数表达式 CSE) 判据: %s ==' % ('PASS' if not bad else 'RED'))
    return 0 if not bad else 1


if __name__ == '__main__':
    sys.exit(main())
