#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""check_mid_inline —— M5a 判据：无循环 static leaf 内联切片（独立位 256 · `--no-mid-inline`）（2026-12-28 · 虾米）。

口径（施工表 v2 · M5a 小切片）：
  * 仅 -O2 + `中端允(256)`（`--no-mid-inline` / `QCC_MID_OFF=inline` 关；`--no-mid-all` 含 256；`-g` 不内联）。
  * 仅 **static/私有** 单参/无参 leaf：单条 `return <纯 32 位有符号 int 表达式>`；
    表达式白名单 = 整常量 / 形参变量 / 纯二元（+ - * & | ^ << >>），无调用/写/内存/浮点/64 位/转换；
    形参 = 4 字节有符号 int（变量表 flag 核验），返回 = 4 字节有符号 int（返宽表/返无符/浮返/长返/指针/构返/错误返 全核）；
    实参 = 纯 变量 或 常量（4 字节有符号 int；无副作用；非静态/非指针/非数组/非浮/非长/非窄/非无符/非可空）；每次出现克隆新副本。
  * 解析期 AST 替换（体表式克隆 + 形参节点换实参副本），跳过 call/ret 与参数槽；不内联：非常量函数/原型先行后定义/体内引用全局/实参带副作用（i++、i+1）/unsigned/long long/非static/递归或含调用体。
  * `[IR-STATS] mid` 追加 ` inline=%d/%d`（hit 含 inline）；`--help` 同步。
探针（gcc -O0 金标准）：
  · 主探针：op0..3、direct、noarg、sq（循环内直接调用多次）；断言 -O2 `inline` hit>0、`--no-mid-inline` `inline=0/0` 且 off 含 256、O2!=O1、O2NO!=O2、O2NO==QCC_MID_OFF=inline、O2ALL==O1、输出==gcc。
  · 负探针：add3(i++)（副作用实参 不得重复求值）/ add3(i+1) / uf(unsigned) / lf(long long) / addg(全局引用) / pub(非static) / cb(体内调用) / call_later(前向声明后定义) —— 输出==gcc（正确走原调用或内联后语义一致）。
  · 各档：-O0 / -O1 / -O2 / -O2 --no-mid-inline / -O2 --no-mid-all / QCC_MID_OFF=inline 输出+rc == gcc；`-c`：O2 != O1、--no-mid-all == O1。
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
static int op0(int x) { return x + 3; }
static int op1(int x) { return x * 5 + 1; }
static int op2(int x) { return (x ^ 17) - 2; }
static int op3(int x) { return x - 7; }
static int direct(int x) { return (x & 255) + 11; }
static int noarg(void) { return 42; }
static int sq(int x) { return x * x; }
int main(void) {
    int i, s = 1;
    for (i = 0; i < 200; i++) {
        int t = i & 3;
        if (t == 0) s += op0(i);
        else if (t == 1) s += op1(i);
        else if (t == 2) s += op2(i);
        else s += op3(i);
        s += direct(i) + noarg() + sq(t);
        s = (s * 3) & 0x7fffffff;
    }
    printf("%d\n", s);
    return 0;
}
'''

SRC_NEG = r'''#include <stdio.h>
static int add3(int x) { return x + 3; }
static unsigned uf(unsigned x) { return x + 3u; }
static long long lf(long long x) { return x + 5; }
static int g = 5;
static int addg(int x) { return x + g; }
int pub(int x) { return x + 7; }
static int helper(int x);
static int cb(int x) { return helper(x) + 1; }
static int helper(int x) { return x + 9; }
static int later(int);
static int call_later(int x) { return later(x); }
static int later(int x) { return x + 11; }
int main(void) {
    int i = 2, s = 0;
    s += add3(i++);
    s += add3(i + 1);
    s += (int)uf(7u);
    s += (int)lf(9LL);
    s += addg(4);
    s += pub(5);
    s += cb(6);
    s += call_later(8);
    printf("%d %d\n", s, i);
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
    w = tmp_dir('qcc_midinline')
    env = clean_env()
    bad = []

    def gcc_expect(srcpath, tag):
        g = os.path.join(w, 'gcc_%s.exe' % tag)
        gr = subprocess.run(['gcc', '-O0', '-w', srcpath, '-o', g], capture_output=True, timeout=120)
        if gr.returncode != 0:
            return None
        return (subprocess.run([g], capture_output=True, timeout=30).stdout or b'').decode('utf-8', 'replace').strip()

    def run_set(label, code, must_change):
        sp = os.path.join(w, 'in_%s.c' % label)
        open(sp, 'w', encoding='ascii', newline='\n').write(code)
        gout = gcc_expect(sp, label)
        if gout is None:
            bad.append('%s gcc 编译失败' % label); return {}
        rows = {}
        cases = [('O0', ['-O0'], {}), ('O1', ['-O1'], {}),
                 ('O2', ['-O2'], {'QCC_IR_STATS': '1', 'QCC_DBG_MID': '1'}),
                 ('O2NO', ['-O2', '--no-mid-inline'], {'QCC_IR_STATS': '1'}),
                 ('O2ALL', ['-O2', '--no-mid-all'], {}),
                 ('O2ENV', ['-O2'], {'QCC_MID_OFF': 'inline'})]
        for tag, flags, ex in cases:
            e = dict(env); e.update(ex)
            exe = os.path.join(w, 'in_%s_%s.exe' % (label, tag))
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
                    bad.append('%s: -O2 == -O1（inline 未产生可见差）' % label)
                if h['O2NO'] == h['O2']:
                    bad.append('%s: -O2 --no-mid-inline == -O2（关 inline 无可见差）' % label)
            if h['O2NO'] != h['O2ENV']:
                bad.append('%s: QCC_MID_OFF=inline != --no-mid-inline' % label)
            if h['O2ALL'] != h['O1']:
                bad.append('%s: -O2 --no-mid-all != -O1' % label)
        return rows

    rm = run_set('main', SRC_MAIN, True)
    rn = run_set('neg', SRC_NEG, False)
    if 'O2' in rm:
        ml = mid_line(rm['O2'][3])
        v = mid_field(ml, 'inline')
        if not v or v[0] <= 0:
            bad.append('主探针 -O2 inline 命中未 >0: %r (mid=%r)' % (v, ml[:230]))
        if not any('[MID] inline 名=' in l for l in rm['O2'][3].splitlines()):
            bad.append('主探针 -O2 缺 [MID] inline 名= 调试行')
    if 'O2NO' in rm:
        mn = mid_line(rm['O2NO'][3])
        vn = mid_field(mn, 'inline')
        if not vn or vn[0] != 0:
            bad.append('主探针 -O2 --no-mid-inline inline 应=0/..: %r (mid=%r)' % (vn, mn[:230]))
        moff = re.search(r'\boff=(\d+)', mn)
        if not moff or (int(moff.group(1)) & 256) == 0:
            bad.append('主探针 --no-mid-inline off 未含 256: %r' % mn[:170])
    objs = {}
    spm = os.path.join(w, 'in_main.c')
    for tag, flags in [('cO1', ['-O1']), ('cO2', ['-O2']), ('cO2ALL', ['-O2', '--no-mid-all'])]:
        obj = os.path.join(w, 'in_%s.o' % tag)
        rr = subprocess.run([cc, '-c', spm, '-o', obj] + flags, capture_output=True, env=env, timeout=120)
        if rr.returncode != 0 or not os.path.exists(obj):
            bad.append('-c %s rc=%d' % (tag, rr.returncode)); continue
        objs[tag] = sha(obj)
    if len(objs) == 3:
        if objs['cO2'] == objs['cO1']:
            bad.append('-c: -O2 对象 == -O1（inline 未生效）')
        if objs['cO2ALL'] != objs['cO1']:
            bad.append('-c: -O2 --no-mid-all != -O1')
    # legacy 路径：inline 不进 legacy (-O2 == -O1)
    e = dict(env); e[_QCGEN] = 'legacy'
    legs = {}
    for tag, flags in [('legO1', ['-O1']), ('legO2', ['-O2'])]:
        exe = os.path.join(w, 'in_%s.exe' % tag)
        rr = subprocess.run([cc] + flags + [spm, '-o', exe], capture_output=True, env=e, timeout=120)
        if rr.returncode != 0 or not os.path.exists(exe):
            bad.append('legacy %s rc=%d' % (tag, rr.returncode)); continue
        legs[tag] = sha(exe)
    if len(legs) == 2 and legs['legO1'] != legs['legO2']:
        bad.append('legacy -O2 != legacy -O1（inline 泄漏进 legacy 路径）')
    # -S 文本路径：-O1 == -O2 文本（inline 不进文本路径）
    txts = {}
    for tag, flags in [('sO1', ['-S', '-O1']), ('sO2', ['-S', '-O2'])]:
        out = os.path.join(w, 'in_%s' % tag)
        rr = subprocess.run([cc] + flags + [spm, '-o', out], capture_output=True, env=env, timeout=120)
        if rr.returncode != 0:
            bad.append('%s rc=%d' % (tag, rr.returncode)); continue
        p = out + '.asm' if os.path.exists(out + '.asm') else out
        if not os.path.exists(p):
            bad.append('%s 无 asm 产物' % tag); continue
        txts[tag] = open(p, encoding='utf-8', errors='replace').read()
    if len(txts) == 2 and txts['sO1'] != txts['sO2']:
        bad.append('-S 文本: -O1 != -O2（inline 不应进文本路径）')
    print('[inl] main qcc=%r' % ({k: v[1] for k, v in rm.items()},))
    print('[inl] neg qcc=%r' % ({k: v[1] for k, v in rn.items()},))
    print('[inl] -O2 mid: %s' % mid_line(rm.get('O2', (0, '', '', ''))[3])[:250])
    print('[inl] -O2 --no-mid-inline mid: %s' % mid_line(rm.get('O2NO', (0, '', '', ''))[3])[:250])
    print('[inl] sha12: %s' % ' '.join('%s=%s' % (k, v[2]) for k, v in rm.items()))
    if bad:
        print('== M5a leaf 内联 判据: FAIL ==')
        for b in bad:
            print('  - ' + b)
        return 1
    print('== M5a leaf 内联 判据: PASS ==')
    return 0


if __name__ == '__main__':
    sys.exit(main())
