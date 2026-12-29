#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""check_mid_licm —— 中端二阶段 K6 LICM 判据（-O2 发射期；位 8 licm）。

探针含三个循环（白名单纯整数循环）：
  · f8: 8 字节 (long long) 循环 + 循环不变纯计算 `n * 3 + n * 5`（n 只读）→ hoist 到 r10；
  · f4: 32 位 (int) 同类不变计算 → hoist；
  · ro: 循环内只读标量 `n` 的 load → hoist（r10）。
  · gunh: `s += ~n;`（K6k 中端提不变 补一元 非/位非：旧判定遇一元 =0 只 hoist 子 load `n`
    （根=load 码）；补后整 `~n` 为不变根（根=位非码）；单独编译 + 日志 `根=` 字段 + 结果 == gcc（含 64 位全值累计，验宽不截断））。
gcc -O0 为金标准。

断言：
  1. -O0 / -O1 / -O2 / -O2 --no-mid-licm / -O2 QCC_MID_OFF=licm / -O2 --no-mid-all 运行输出 == gcc；
  2. -O2 产物 != -O1；-O2 --no-mid-licm 与 -O2 有可见差且 == QCC_MID_OFF=licm；--no-mid-all == -O1；
  3. QCC_DBG_MID=1：-O2 有 `[MID] licm hoist=` 行 ≥3（三循环各 hoist）；-O1 无 `licm`；
     -O2 --no-mid-licm 无 `licm`；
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
static long long f8(long long n) {
    long long i, s = 0;
    for (i = 0; i < 300; i++) s += (i & 7) + (n * 3 + n * 5);
    return s + n;
}
static int f4(int n) {
    int i, s = 0;
    for (i = 0; i < 300; i++) s += (i & 7) + (n * 3 + n * 5);
    return s + n;
}
static long long ro(long long n) {
    long long i, s = 0;
    for (i = 0; i < 200; i++) s += i + n;
    return s + n;
}
int main(void) {
    printf("%lld %d %lld\n", f8(1000003LL), f4(999), ro(12345LL));
    return 0;
}
'''

SRC_UR = r'''#include <stdio.h>
static long long rol(long long n) {
    long long i, s = 0;
    for (i = 0; i < 200; i++) s += i + n;
    return s + n;
}
int main(void) {
    printf("%lld\n", rol(12345LL));
    return 0;
}
'''

SRC_UG = r'''#include <stdio.h>
static long long gunh(long long n) {
    long long i, s = 0;
    for (i = 0; i < 300; i++) s += ~n;
    return s + n;
}
int main(void) {
    printf("%lld\n", gunh(1000003LL));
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
    w = tmp_dir('qcc_midlicm')
    src = os.path.join(w, 'mid_licm.c')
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
                              ('O2NO', ['-O2', '--no-mid-licm'], {'QCC_DBG_MID': '1'}),
                              ('O2ENV', ['-O2'], {'QCC_MID_OFF': 'licm'}),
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
        hst = [l for l in lines if '[MID] licm hoist=' in l]
        if tag == 'O2' and len(hst) < 3:
            bad.append('O2 [MID] licm hoist 行 <3 (三循环应各 hoist): %d' % len(hst))
        if tag == 'O1' and hst:
            bad.append('O1 出现 licm hoist 行 (%d)' % len(hst))
        if tag == 'O2NO' and hst:
            bad.append('O2 --no-mid-licm 出现 licm hoist 行 (%d)' % len(hst))
    if len(exe) == 6:
        h = {k: sha(v) for k, v in exe.items()}
        if not (h['O2'] != h['O1']):
            bad.append('O2 产物 == O1 (LICM 未生效)')
        if not (h['O2NO'] != h['O2']):
            bad.append('O2 --no-mid-licm == 全开 (关 licm 无可见差)')
        if not (h['O2ENV'] == h['O2NO']):
            bad.append('O2 QCC_MID_OFF=licm != --no-mid-licm')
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
            bad.append('-c: O2 对象 == O1 (LICM 未生效)')
        if not (objs['cOFF'] == objs['cO1']):
            bad.append('-c: O2 全关 != O1')
    # K6k: 单独编译 rol(只读标量 load 不变) 与 gunh(~n 一元不变), 用日志 `根=` 辨 hoist 根算子
    import re as _re
    def _one(tag, code, flags, extra):
        sp = os.path.join(w, tag + '.c')
        open(sp, 'w', encoding='ascii', newline='\n').write(code)
        env = dict(env0)
        if extra:
            env.update(extra)
        out = os.path.join(w, tag + '.exe')
        r = subprocess.run([cc] + flags + [sp, '-o', out], capture_output=True, env=env, cwd=w)
        txt = ((r.stdout or b'') + (r.stderr or b'')).decode('utf-8', 'replace')
        return r.returncode, out, txt
    rc_r, exe_r, txt_r = _one('licm_ur', SRC_UR, ['-O2'], {'QCC_DBG_MID': '1'})
    rc_g, exe_g, txt_g = _one('licm_ug', SRC_UG, ['-O2'], {'QCC_DBG_MID': '1'})
    if rc_r != 0 or rc_g != 0:
        bad.append('licm 扩展探针编译失败 rc=%d/%d' % (rc_r, rc_g))
    else:
        gx_r = os.path.join(w, 'gcc_ur.exe'); gx_g = os.path.join(w, 'gcc_ug.exe')
        open(os.path.join(w, 'ur.c'), 'w', encoding='ascii', newline='\n').write(SRC_UR)
        open(os.path.join(w, 'ug.c'), 'w', encoding='ascii', newline='\n').write(SRC_UG)
        subprocess.run(['gcc', '-O0', os.path.join(w, 'ur.c'), '-o', gx_r], capture_output=True)
        subprocess.run(['gcc', '-O0', os.path.join(w, 'ug.c'), '-o', gx_g], capture_output=True)
        exp_r = (subprocess.run([gx_r], capture_output=True).stdout or b'').decode('utf-8', 'replace').strip()
        exp_g = (subprocess.run([gx_g], capture_output=True).stdout or b'').decode('utf-8', 'replace').strip()
        for nm, ex, exp in [('licm_ur', exe_r, exp_r), ('licm_ug', exe_g, exp_g)]:
            rr = subprocess.run([ex], capture_output=True)
            got = (rr.stdout or b'').decode('utf-8', 'replace').strip()
            if rr.returncode != 0 or got != exp:
                bad.append('%s run rc=%d out=%r != %r' % (nm, rr.returncode, got, exp))
        root_r = _re.findall(r'\[MID\] licm hoist=1 .*?根=(-?\d+)', txt_r)
        root_g = _re.findall(r'\[MID\] licm hoist=1 .*?根=(-?\d+)', txt_g)
        if not root_r:
            bad.append('licm 日志缺 根= 字段 (rol): 先红 — licm hoist 日志未带根算子码')
        if not root_g:
            bad.append('licm 日志缺 根= 字段 (gunh): 先红 — licm hoist 日志未带根算子码')
        if root_r and root_g:
            if root_r[-1] == root_g[-1]:
                bad.append('gunh 的 hoist 根码 == rol 的 load 根码 (%s): ~n 仍以子 load 为根 (中端提不变 未补一元 非/位非)' % root_r[-1])
    rc_gn, exe_gn, txt_gn = _one('licm_ugno', SRC_UG, ['-O2', '--no-mid-licm'], {'QCC_DBG_MID': '1'})
    if rc_gn == 0 and exe_g and os.path.exists(exe_g):
        if sha(exe_g) == sha(exe_gn):
            bad.append('gunh: -O2 == -O2 --no-mid-licm (LICM 未生效)')
    for b in bad:
        print('FAIL', b)
    print('== K6 LICM (循环不变纯计算 hoist) 判据: %s ==' % ('PASS' if not bad else 'RED'))
    return 0 if not bad else 1


if __name__ == '__main__':
    sys.exit(main())
