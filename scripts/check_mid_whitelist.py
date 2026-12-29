#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""check_mid_whitelist —— M4a 判据：K4v/K5/K6 共同白名单扩 抽除/抽余 安全形态（2026-12-28 · 虾米）。

口径（施工表 v2 · M4a）：
  * 只放宽「32 位整型 + 右为编译期整常量非 0（有符号排除 -1）」的 抽除/抽余（不 trap、不写、
    纯整除余）；右非常量 / 64 位 / 除 0 保持 fail-closed 整循环拒（原样不动）。
    注：负字面量（如 `x / (-7)`）在本编译器 L1 为 抽调（一元负内建），非 抽整常量 ⟹ 除安 返 0、整循环拒（与 M4c 同口径）。
  * 除/余 仍进 K4v promo / K6 LICM / K5 GVN / K5d if-PRE（除法结果纯，常量除数可 hoist/预计算）。
  * r9 冲突（`算寄存器(行降/度未)` 内部 `移寄存器(9,0)` 写 r9d）与 promo 选2=r9 的冲突：
    promo 激活时 32 位 idiv 除/余临时除数改 r1（ecx），--no-mid-magic 下也在 promo 循环内 == gcc。
  * `抽整比` 递归缺口核验：非安全叶（数组下标/成员读等）的整比仍整循环拒（N1d 口径不倒退）。

探针（gcc -O0 金标准）：
  · dl：无符号 bitops 形态循环 `s += (i&255)+((i>>8)&255); if ((i&31)==0) s += i/7 + i%13;`
        —— 原被白名单整拒（promo/licm/gvn=0 全不跑）；改后 -O2 必 promo 开（2 槽 r8/r9）+ magic 命中，
        且 `--no-mid-magic`（idiv 路径）仍 == gcc（r9 冲突回归门）。
  · hoistd：循环不变 `n / 7`（n 只读）→ LICM hoist 根=抽除(1014)。
  · gvnd：同语句重复 `(i + n) / 7` 两次 → GVN 存/取。
  · ifd：两分支共享 `(i + n) / 3` → if-PRE 预计算（gvn pre 标/存）。
  · badidx：`if (arr[i] == 0)` 整比非安全叶 → 仍整循环拒（promo=0/licm=0/gvn=0，抽整比 fail-closed）。
  · vard：除数为变量 d 的循环 → 仍整循环拒（promo=0 命中）；输出 == gcc。
  · 边界 EDGE_S（有符号 /7 %13 /5，负运行时被除数）、EDGE_U（无符号 %3000000000u）、EDGE_LL（64 位 /7 → 拒）、
    EDGE_M1（x/(-1)）、EDGE_MIX（同循环 常量+变量 除数 → 整循环拒）：输出均 == gcc。

断言：
  1. 各档（-O0/-O1/-O2/-O2 --no-mid-promo/-O2 --no-mid-licm/-O2 --no-mid-gvn/-O2 --no-mid-magic/
     -O2 --no-mid-all/QCC_MID_OFF=promo）运行输出+rc == gcc；
  2. -O2 != -O1；--no-mid-all == -O1；QCC_MID_OFF=promo == --no-mid-promo；--no-mid-promo/--no-mid-licm/
     --no-mid-gvn 各与 -O2 有可见差；--no-mid-magic != -O1（关 magic 后 promo/licm/gvn 仍生效）；
  3. 分项编译：dl -O2 有 `[MID] promo 开`/`[IR-STATS] mid` promo hit>0、magic hit>0，dl --no-mid-magic == gcc 且 promo hit>0；
     hoistd -O2 `[MID] licm hoist=1` 且 根=1014；gvnd -O2 有 `[MID] gvn 存`+`取`；ifd -O2 有 `[MID] gvn pre 标`+`pre 存`；
     badidx/vard -O2 统计 promo=0/.. licm=0/.. gvn=0/..（整循环拒）；
  4. -c：-O2 -c != -O1 -c；-O2 --no-mid-all -c == -O1 -c。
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
static unsigned int dl(unsigned int n) {
    unsigned int i, s = 0;
    for (i = 0; i < n; i++) {
        s += (i & 255u) + ((i >> 8) & 255u);
        if ((i & 31) == 0) s += i / 7 + i % 13;
    }
    return s;
}
static int hoistd(int n) {
    int i, s = 0;
    for (i = 0; i < 300; i++) s += i + n / 7;
    return s;
}
static int gvnd(int n) {
    int i, s = 0;
    for (i = 0; i < 300; i++) {
        int a = (i + n) / 7;
        int b = (i + n) / 7;
        s += a + b + (i & 7);
    }
    return s;
}
static int ifd(int n) {
    int i, s = 0;
    for (i = 0; i < 300; i++) {
        if (i & 1) s += (i + n) / 3;
        else s ^= (i + n) / 3;
    }
    return s;
}
static int smod(int x) {
    int i;
    for (i = 1; i < 5; i++) x = x / 7 + x % 13 + i % 5;
    return x;
}
int main(void) {
    printf("%u %d %d %d %d\n", dl(10000u), hoistd(77), gvnd(1000003), ifd(999), smod(12345));
    return 0;
}
'''

SRC_BAD = r'''#include <stdio.h>
static int arr[16];
static int badidx(int n) {
    int i, s = 0;
    for (i = 0; i < 16; i++) {
        if (arr[i] == 0) s += i;
    }
    return s + n;
}
int main(void) {
    printf("%d\n", badidx(5));
    return 0;
}
'''

SRC_VARD = r'''#include <stdio.h>
static int vard(int n, int d) {
    int i, s = 0;
    for (i = 0; i < 100; i++) s += i / d + (i & 7) + n;
    return s;
}
int main(void) { printf("%d\n", vard(1000, 7)); return 0; }
'''

SRC_EDGE_S = r'''#include <stdio.h>
static int es(int n, int x) {
    int i, s = 0;
    for (i = 0; i < 300; i++) {
        s += x / 7 + x % 13 + (i + n) / 5 + (i & 7);
        x = x * 3 + i;
    }
    return s;
}
int main(void) { printf("%d\n", es(77, -123456)); return 0; }
'''

SRC_EDGE_U = r'''#include <stdio.h>
static unsigned int eu(unsigned int n) {
    unsigned int i, s = 0;
    for (i = 0; i < 300; i++) s += (i + n) / 3000000000u + (i + n) % 7u + (i & 7u);
    return s;
}
int main(void) { printf("%u\n", eu(3000000001u)); return 0; }
'''

SRC_EDGE_LL = r'''#include <stdio.h>
static long long ell(long long n) {
    long long i, s = 0;
    for (i = 0; i < 300; i++) s += (i + n) / 7 + (i & 7);
    return s;
}
int main(void) { printf("%lld\n", ell(1000003LL)); return 0; }
'''

SRC_EDGE_M1 = r'''#include <stdio.h>
static int em1(int n) {
    int i, s = 0;
    for (i = 0; i < 300; i++) s += (i + n) / (-1) + (i & 7);
    return s;
}
int main(void) { printf("%d\n", em1(12345)); return 0; }
'''

SRC_EDGE_MIX = r'''#include <stdio.h>
static int emix(int n, int d) {
    int i, s = 0;
    for (i = 0; i < 100; i++) s += i / 7 + i / d + (i & 7) + n;
    return s;
}
int main(void) { printf("%d\n", emix(1000, 7)); return 0; }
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
    w = tmp_dir('qcc_midwl')
    env = clean_env()
    bad = []

    def gcc_expect(srcpath, tag):
        gx = os.path.join(w, 'gcc_%s.exe' % tag)
        gr = subprocess.run(['gcc', '-O0', '-w', srcpath, '-o', gx], capture_output=True, timeout=120)
        if gr.returncode != 0:
            return None
        return (subprocess.run([gx], capture_output=True, timeout=30).stdout or b'').decode('utf-8', 'replace').strip()

    srcm = os.path.join(w, 'mid_wl_main.c')
    open(srcm, 'w', encoding='ascii', newline='\n').write(SRC_MAIN)
    gout = gcc_expect(srcm, 'main')
    if gout is None:
        print('[SKIP] gcc 不可用')
        return 2
    rows = {}
    for tag, flags, extra in [
        ('O0', ['-O0'], None), ('O1', ['-O1'], None),
        ('O2', ['-O2'], {'QCC_IR_STATS': '1', 'QCC_DBG_MID': '1'}),
        ('O2NOP', ['-O2', '--no-mid-promo'], None),
        ('O2NOL', ['-O2', '--no-mid-licm'], None),
        ('O2NOG', ['-O2', '--no-mid-gvn'], None),
        ('O2NOM', ['-O2', '--no-mid-magic'], {'QCC_IR_STATS': '1', 'QCC_DBG_MID': '1'}),
        ('O2ALL', ['-O2', '--no-mid-all'], None),
        ('O2ENVP', ['-O2'], {'QCC_MID_OFF': 'promo'}),
    ]:
        e = dict(env)
        if extra:
            e.update(extra)
        exe = os.path.join(w, 'm_%s.exe' % tag)
        rr = subprocess.run([cc] + flags + [srcm, '-o', exe], capture_output=True, env=e, timeout=120)
        txt = ((rr.stdout or b'') + (rr.stderr or b'')).decode('utf-8', 'replace')
        if rr.returncode != 0 or not os.path.exists(exe):
            bad.append('%s compile rc=%d %s' % (tag, rr.returncode, txt[-150:]))
            continue
        rt = subprocess.run([exe], capture_output=True, timeout=30)
        out = (rt.stdout or b'').decode('utf-8', 'replace').strip()
        rows[tag] = (rt.returncode, out, sha(exe), txt)
        if (rt.returncode, out) != (0, gout):
            bad.append('%s 输出/rc != gcc: %r vs %r' % (tag, (rt.returncode, out), (0, gout)))
    if 'O2' in rows and 'O1' in rows and rows['O2'][2] == rows['O1'][2]:
        bad.append('-O2 == -O1（白名单扩后中端仍无可见差）')
    if 'O2ALL' in rows and 'O1' in rows and rows['O2ALL'][2] != rows['O1'][2]:
        bad.append('-O2 --no-mid-all != -O1')
    if 'O2NOP' in rows and 'O2ENVP' in rows and rows['O2ENVP'][2] != rows['O2NOP'][2]:
        bad.append('QCC_MID_OFF=promo != --no-mid-promo')
    if 'O2' in rows:
        for tg in ('O2NOP', 'O2NOL', 'O2NOG'):
            if tg in rows and rows[tg][2] == rows['O2'][2]:
                bad.append('-O2 %s 与 -O2 产物相同（开关无可见差）' % tg)
    if 'O2M' in rows or 'O2' in rows:
        if 'O2NOM' in rows and 'O1' in rows and rows['O2NOM'][2] == rows['O1'][2]:
            bad.append('-O2 --no-mid-magic == -O1（关 magic 后 promo/licm/gvn 未生效）')
    if 'O2' in rows:
        t2 = rows['O2'][3]
        ml = mid_line(t2)
        pr = mid_field(ml, 'promo'); mg = mid_field(ml, 'magic')
        if not pr or pr[0] <= 0:
            bad.append('-O2 promo 命中未 >0: %r (mid=%r)' % (pr, ml[:160]))
        if not mg or mg[0] <= 0:
            bad.append('-O2 magic 命中未 >0: %r (mid=%r)' % (mg, ml[:160]))
        if not any('[MID] promo 开' in l for l in t2.splitlines()):
            bad.append('-O2 缺 [MID] promo 开 命中（dl 循环应被白名单接受并提升）')
    if 'O2NOM' in rows:
        tn = rows['O2NOM'][3]
        prn = mid_field(mid_line(tn), 'promo')
        if not prn or prn[0] <= 0:
            bad.append('-O2 --no-mid-magic promo 命中未 >0（promo 不应因关 magic 失效）: %r' % (prn,))
        if not any('[MID] promo 开' in l for l in tn.splitlines()):
            bad.append('-O2 --no-mid-magic 缺 [MID] promo 开（idiv×promo 路径未覆盖 = r9 冲突未验）')

    # 分项编译 helper：flags 默认 [-O2] + QCC_IR_STATS/QCC_DBG_MID
    def one(tag, code, flags=('-O2',), want_mid=False):
        sp = os.path.join(w, 'm_%s.c' % tag)
        open(sp, 'w', encoding='ascii', newline='\n').write(code)
        e = dict(env)
        if want_mid:
            e['QCC_IR_STATS'] = '1'; e['QCC_DBG_MID'] = '1'
        out = os.path.join(w, 'm_%s.exe' % tag)
        rr = subprocess.run([cc] + list(flags) + [sp, '-o', out], capture_output=True, env=e, timeout=120)
        txt = ((rr.stdout or b'') + (rr.stderr or b'')).decode('utf-8', 'replace')
        return rr.returncode, out, txt, sp

    def check_one(tag, code, stats_assert=None):
        """stats_assert: dict field -> expected hit (int) or None; 并比 gcc 输出"""
        rc, exe, txt, sp = one(tag, code, want_mid=True)
        if rc != 0:
            bad.append('分项 %s 编译 rc=%d' % (tag, rc)); return
        exp = gcc_expect(sp, tag)
        got = (subprocess.run([exe], capture_output=True, timeout=30).stdout or b'').decode('utf-8', 'replace').strip()
        if got != exp:
            bad.append('分项 %s 输出 %r != gcc %r' % (tag, got, exp))
        if stats_assert:
            ml = mid_line(txt)
            for fld, want in stats_assert.items():
                v = mid_field(ml, fld)
                if want is None:
                    if not v or v[0] <= 0:
                        bad.append('分项 %s %s 命中应>0: %r (mid=%r)' % (tag, fld, v, ml[:160]))
                else:
                    if not v or v[0] != want:
                        bad.append('分项 %s %s 命中应=%d: %r (mid=%r)' % (tag, fld, want, v, ml[:160]))
        return txt

    # hoistd: LICM hoist 根 = 抽除 1014
    t_h = check_one('h', r'''#include <stdio.h>
static int hoistd(int n) {
    int i, s = 0;
    for (i = 0; i < 300; i++) s += i + n / 7;
    return s;
}
int main(void) { printf("%d\n", hoistd(77)); return 0; }
''', {'licm': None})
    if t_h:
        hs = [l for l in t_h.splitlines() if '[MID] licm hoist=' in l]
        if not hs:
            bad.append('hoistd -O2 无 [MID] licm hoist=（除/余常量不变量未 hoist）')
        elif '根=1014' not in hs[-1] and '根=1015' not in hs[-1]:
            bad.append('hoistd -O2 licm hoist 根不是 抽除/抽余(1014/1015): %r' % hs[-1][:160])
    # gvnd: GVN 存/取
    t_g = check_one('g', r'''#include <stdio.h>
static int gvnd(int n) {
    int i, s = 0;
    for (i = 0; i < 300; i++) {
        int a = (i + n) / 7;
        int b = (i + n) / 7;
        s += a + b + (i & 7);
    }
    return s;
}
int main(void) { printf("%d\n", gvnd(1000003)); return 0; }
''', {'gvn': None})
    if t_g:
        if not any('[MID] gvn 存' in l for l in t_g.splitlines()) or not any('[MID] gvn 取' in l for l in t_g.splitlines()):
            bad.append('gvnd -O2 缺 [MID] gvn 存/取（除/余纯整式未进 GVN）')
    # ifd: if-PRE
    t_i = check_one('i', r'''#include <stdio.h>
static int ifd(int n) {
    int i, s = 0;
    for (i = 0; i < 300; i++) {
        if (i & 1) s += (i + n) / 3;
        else s ^= (i + n) / 3;
    }
    return s;
}
int main(void) { printf("%d\n", ifd(999)); return 0; }
''', {'gvn': None})
    if t_i:
        if not any('[MID] gvn pre 标' in l for l in t_i.splitlines()) or not any('[MID] gvn pre 存' in l for l in t_i.splitlines()):
            bad.append('ifd -O2 缺 [MID] gvn pre 标/存（除/余 if-PRE 未生效）')
    # 负例：badidx（抽整比 非安全叶）+ vard（变量除数）+ 64位 + 混合 → 整循环拒（promo/licm/gvn=0）
    for nm, code in (('badidx', SRC_BAD), ('vard', SRC_VARD), ('edge_ll', SRC_EDGE_LL), ('edge_mix', SRC_EDGE_MIX)):
        check_one(nm, code, {'promo': 0, 'licm': 0, 'gvn': 0})
    # 边界正例：有符号负常量 / 无符号大常量 → 安全形入白名单 (promo>0)，且 -O2NOM 输出 == gcc
    for nm, code in (('edge_s', SRC_EDGE_S), ('edge_u', SRC_EDGE_U)):
        check_one(nm, code, {'promo': None})
        rc, exe, txt, sp = one(nm + '_nom', code, flags=('-O2', '--no-mid-magic'))
        if rc != 0:
            bad.append('%s --no-mid-magic 编译 rc=%d' % (nm, rc))
        else:
            exp = gcc_expect(sp, nm)
            got = (subprocess.run([exe], capture_output=True, timeout=30).stdout or b'').decode('utf-8', 'replace').strip()
            if got != exp:
                bad.append('%s --no-mid-magic 输出 %r != gcc %r' % (nm, got, exp))
    # EDGE_M1 (x / (-1)): 只验输出 == gcc（可能折叠/可能整循环拒，不锁命中）
    check_one('edge_m1', SRC_EDGE_M1, None)

    # -c 模式
    objs = {}
    for tag, flags in [('cO1', ['-O1']), ('cO2', ['-O2']), ('cO2ALL', ['-O2', '--no-mid-all'])]:
        obj = os.path.join(w, 'm_%s.o' % tag)
        rr = subprocess.run([cc, '-c', srcm, '-o', obj] + flags, capture_output=True, env=env, timeout=120)
        if rr.returncode != 0 or not os.path.exists(obj):
            bad.append('-c %s rc=%d' % (tag, rr.returncode)); continue
        objs[tag] = sha(obj)
    if len(objs) == 3:
        if objs['cO2'] == objs['cO1']:
            bad.append('-c: -O2 对象 == -O1（白名单扩未生效）')
        if objs['cO2ALL'] != objs['cO1']:
            bad.append('-c: -O2 --no-mid-all != -O1')
    print('[wl] gcc=%r qcc=%r' % (gout, {k: v[1] for k, v in rows.items()}))
    print('[wl] -O2 mid: %s' % (mid_line(rows.get('O2', (0, '', '', ''))[3])[:220]))
    print('[wl] -O2 --no-mid-magic mid: %s' % (mid_line(rows.get('O2NOM', (0, '', '', ''))[3])[:220]))
    print('[wl] sha12: %s' % ' '.join('%s=%s' % (k, v[2]) for k, v in rows.items()))
    if bad:
        print('== M4a 白名单扩(除/余) 判据: FAIL ==')
        for b in bad:
            print('  - ' + b)
        return 1
    print('== M4a 白名单扩(除/余) 判据: PASS ==')
    return 0


if __name__ == '__main__':
    sys.exit(main())
