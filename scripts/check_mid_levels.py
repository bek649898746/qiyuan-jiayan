#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""check_mid_levels —— K7 优化级口径判据（-O0/-O1/-O2/-O × IR 接管 × 中端 pass × legacy 反选 × -S 文本边界）。

口径（2026-12-27 冻结；2026-12-28 C1 按实况更新 pass 清单）：
  * 默认 == -O1（字节 parity）；-O0 != -O1；-O2 == -O（-O 是 -O2 别名）。
  * -O2 = -O1 + 中端 pass（dce / rot[含 lea] / gvn / licm / promo；`--no-mid-*` 逐个可关 → `--no-mid-all` 回 -O1 字节；cse 位预留无实现）。
  * 五档（默认/-O0/-O1/-O2/-O）运行输出逐档 == gcc -O0 金标准（-O2 可变但须 oracle / run eq）。
  * 后端开关（_QCGEN）=legacy：中端 pass 不进 legacy 路径（legacy -O2 == legacy -O1；legacy -O2 != IR -O2）。
  * -S 文本路径：不接管 IR、不触发 -O2 中端 pass（-S -O1 文本 == -S -O2 文本；文本不含 循环左移/lea r0）。
  * -Opt / -OptFull 链 = -S 文本 + opt_zh(--peep-only | full) + asm_zh（文本层，与 IR 中端分层；不在本判据内跑链）。
退出码: 0 = PASS / 1 = RED
"""
import argparse
from qcc_codegen import ENV_VAR as _QCGEN  # 唯一真源 (qcc_codegen_single_check)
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
static unsigned int m3(unsigned int x) { return (x * 3u) + (x * 5u) + (x * 9u); }
static int f(int a) { int t; t = a * 7 + 1; t = a + 3; return t; }
int main(void) {
    unsigned int x = 0x12345678u;
    for (int i = 0; i < 1000; i++) x = r5(x) ^ m3((unsigned int)i);
    printf("%u %d\n", x, f(5));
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
    w = tmp_dir('qcc_midlev')
    src = os.path.join(w, 'mid_lev.c')
    open(src, 'w', encoding='ascii', newline='\n').write(SRC)
    gx = os.path.join(w, 'gcc.exe')
    gr = subprocess.run(['gcc', '-O0', src, '-o', gx], capture_output=True)
    if gr.returncode != 0:
        print('FAIL gcc 金标准编译失败'); return 1
    expect = (subprocess.run([gx], capture_output=True).stdout or b'').decode('utf-8', 'replace').strip()
    env0 = {k: v for k, v in os.environ.items() if k not in ('QCC_IR_STATS', 'QCC_DUMP', _QCGEN)}
    env0['QCC_RT_PATH'] = RT
    bad = []
    res = {}

    def comp(tag, flags, extra=None):
        env = dict(env0)
        if extra:
            env.update(extra)
        exe = os.path.join(w, tag + '.exe')
        r = subprocess.run([cc] + flags + [src, '-o', exe], capture_output=True, env=env, cwd=w)
        if r.returncode != 0:
            bad.append('%s compile rc=%d' % (tag, r.returncode)); return
        rr = subprocess.run([exe], capture_output=True)
        got = (rr.stdout or b'').decode('utf-8', 'replace').strip()
        if rr.returncode != 0 or got != expect:
            bad.append('%s run rc=%d out=%r != %r' % (tag, rr.returncode, got, expect))
        res[tag] = sha(exe)

    for tag, flags, extra in [
        ('default', [], None), ('O0', ['-O0'], None), ('O1', ['-O1'], None),
        ('O2', ['-O2'], None), ('O', ['-O'], None),
        ('O2alloff', ['-O2', '--no-mid-all'], None),
        ('legO1', ['-O1'], {_QCGEN: 'legacy'}),
        ('legO2', ['-O2'], {_QCGEN: 'legacy'}),
    ]:
        comp(tag, flags, extra)
    if len(res) == 8:
        if not (res['default'] == res['O1']):
            bad.append('默认 != -O1（字节 parity）')
        if not (res['O0'] != res['O1']):
            bad.append('-O0 == -O1（应不同：关折叠/恒等/幂二除/IR）')
        if not (res['O2'] == res['O']):
            bad.append('-O2 != -O（别名应同）')
        if not (res['O2'] != res['O1']):
            bad.append('-O2 == -O1（探针含 rot/lea/dce，中端 pass 应生效）')
        if not (res['O2alloff'] == res['O1']):
            bad.append('-O2 --no-mid-all != -O1')
        if not (res['legO2'] == res['legO1']):
            bad.append('legacy -O2 != legacy -O1（中端 pass 不应进 legacy 路径）')
        if not (res['legO2'] != res['O2']):
            bad.append('legacy -O2 == IR -O2（应不同：中端 pass 只在 IR 主路）')
    # -S 文本路径：-O1 == -O2 文本；不含 中端 指令
    txts = {}
    for tag, flags in [('sO1', ['-S', '-O1']), ('sO2', ['-S', '-O2'])]:
        out = os.path.join(w, tag)
        env = dict(env0)
        r = subprocess.run([cc] + flags + [src, '-o', out], capture_output=True, env=env, cwd=w)
        if r.returncode != 0:
            bad.append('%s rc=%d' % (tag, r.returncode)); continue
        p = out + '.asm' if os.path.exists(out + '.asm') else out
        if not os.path.exists(p):
            bad.append('%s 无 asm 产物' % tag); continue
        txts[tag] = open(p, encoding='utf-8', errors='replace').read()
    if len(txts) == 2:
        if txts['sO1'] != txts['sO2']:
            bad.append('-S 文本: -O1 != -O2（文本路径不应触发中端 pass）')
        for pat in ('循环左移', 'lea r0'):
            if pat in txts['sO2']:
                bad.append('-S 文本含中端指令 %r（文本路径不应触发）' % pat)
    for b in bad:
        print('FAIL', b)
    print('== K7 优化级口径判据: %s ==' % ('PASS' if not bad else 'RED'))
    return 0 if not bad else 1


if __name__ == '__main__':
    sys.exit(main())
