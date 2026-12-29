#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""check_mid_g1_ra_stage1 —— G1 立红判据：RA 两台阶（施工表 0-E · 1c-3a/1c-3b · 位 8192/16384）。

口径（蓝图 G1 · 先红后绿；今天应 RED）：
  G1-a  `--no-mid-ra` 选项存在：`cc --no-mid-ra -c probe` rc==0（今天 rc=1「无法打开 --no-mid-ra」）。
  G1-b  （台阶 1 · 1c-3a 只读接线）快照可查 且 sha 不变：
        `QCC_DUMP=ra` + `-O2 -c` 的 stderr 有 `[RA]` 行（含 放行集 r8/r9），
        且 开 dump 与否 产物 sha 相同（只读阶段零产物影响）。
  G1-c  （台阶 2 · 1c-3b 改号生效）sha 必须不同：`-O2 -c` 产物 != `-O2 --no-mid-ra -c` 产物。
  G1-d  回旧字节：`bench/g1_ra_baseline.json` 有 `sha_no_ra`（1c-3b 落地后登记），
        且 `-O2 --no-mid-ra` 产物 sha == 该基线（关 RA = 回旧字节）。

用法: python -X utf8 scripts/check_mid_g1_ra_stage1.py [--cc qcc_zh_seed.exe]
退出码: 0 = PASS / 1 = RED（今天 必 RED：G1-a 未实现）/ 2 = 环境缺
"""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RT = os.path.join(REPO, 'srclib', 'qcc_rt.c')
BASELINE = os.path.join(REPO, 'bench', 'g1_ra_baseline.json')

PROBE = r'''#include <stdio.h>
int f(int a, int b, int c, int d, int e, int g, int h) {
    int t0 = a + b, t1 = c + d, t2 = e + g;
    int t3 = t0 * t1 + t2 * h;
    int t4 = t3 + t0 - t1 + t2;
    return t4 + t3 * 3 + t0;
}
int main(void) { printf("%d\n", f(1, 2, 3, 4, 5, 6, 7)); return 0; }
'''


def run(cc, args, env, tmo=180):
    r = subprocess.run([cc] + args, cwd=REPO, env=env, capture_output=True, timeout=tmo)
    return r.returncode, ((r.stderr or b'') + (r.stdout or b'')).decode('utf-8', 'replace')


def sha(p):
    return hashlib.sha256(open(p, 'rb').read()).hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(REPO, 'qcc_zh_seed.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(REPO, a.cc)
    if not os.path.exists(cc):
        print('[环境] 找不到编译器: %s' % cc)
        return 2
    env = dict(os.environ)
    env['QCC_RT_PATH'] = RT
    for k in list(env):
        if k.startswith('QCC_DBG') or k in ('QCC_CODEGEN', 'QCC_DUMP', 'QCC_MID_OFF', 'QCC_IR_STATS', 'QCC_MID_TRACE'):
            env.pop(k, None)
    work = tempfile.mkdtemp(prefix='qcc_g1ra_')
    bad = []
    info = []
    try:
        src = os.path.join(work, 'probe.c')
        open(src, 'w', encoding='utf-8', newline='\n').write(PROBE)
        o_on = os.path.join(work, 'on.o')
        o_off = os.path.join(work, 'off.o')
        o_dmp = os.path.join(work, 'dmp.o')

        # G1-a: --no-mid-ra 选项存在
        # P0-1 (2026-12-30 虾米 · 修假阳): o_off 必须与 o_on 同档 (-O2) —— 原缺 -O2 ⟹ o_off 是默认 -O1 产物,
        #   G1-c 拿 -O1 字节比 -O2 字节恒「不同」⟹ 假红「RA 生效」; 补 -O2 后 G1-c 才是真正的「-O2 vs -O2 --no-mid-ra」比较
        rc_a, out_a = run(cc, ['-O2', '--no-mid-ra', '-c', src, '-o', o_off], env)
        if rc_a != 0 or '无法打开 --no-mid-ra' in out_a:
            bad.append('G1-a `--no-mid-ra` 不存在 (rc=%d: %s)' % (rc_a, out_a.strip().splitlines()[0][:90] if out_a.strip() else ''))
        else:
            info.append('G1-a `--no-mid-ra` 存在 (rc=0)')

        # -O2 (RA on) / -O2 --no-mid-ra (RA off)
        rc_on, out_on = run(cc, ['-O2', '-c', src, '-o', o_on], env)
        if rc_on != 0:
            bad.append('G1 基础: -O2 -c rc=%d' % rc_on)
        if os.path.exists(o_on):
            h_on = sha(o_on)
            info.append('G1 sha: RA-on %s..' % h_on[:12])
            # G1-b: QCC_DUMP=ra 快照可查 + dump 不改 sha
            e2 = dict(env)
            e2['QCC_DUMP'] = 'ra'
            rc_d, out_d = run(cc, ['-O2', '-c', src, '-o', o_dmp], e2)
            ra_lines = [L for L in out_d.splitlines() if ('[RA]' in L) or ('[RA-' in L and 'ACTIVE' not in L)]
            if rc_d != 0 or not ra_lines:
                bad.append('G1-b QCC_DUMP=ra 无 `[RA]` 快照行 (rc=%d)' % rc_d)
            else:
                if not any(('r8' in L and 'r9' in L) for L in ra_lines):
                    bad.append('G1-b `[RA]` 快照行 未 含 放行集 r8/r9')
                if os.path.exists(o_dmp) and sha(o_dmp) != h_on:
                    bad.append('G1-b 只读阶段 sha 变了 (dump 影响产物)')
                else:
                    info.append('G1-b 快照可查 (x%d 行) 且 sha 不变' % len(ra_lines))
            if rc_a == 0 and os.path.exists(o_off):
                h_off = sha(o_off)
                # G1-c: 台阶 2 sha 必须不同
                if h_off == h_on:
                    bad.append('G1-c `-O2` 与 `-O2 --no-mid-ra` 产物相同 —— RA 尚未 生效 (台阶 2 未落地)')
                else:
                    info.append('G1-c RA 生效 (sha 不同 %s.. vs %s..)' % (h_on[:8], h_off[:8]))
                # G1-d: 回旧字节 (基线)
                if not os.path.exists(BASELINE):
                    bad.append('G1-d 缺基线 %s (1c-3b 落地时登记 sha_no_ra)' % os.path.relpath(BASELINE, REPO))
                else:
                    try:
                        b = json.load(open(BASELINE, encoding='utf-8'))
                        if b.get('sha_no_ra') != h_off:
                            bad.append('G1-d --no-mid-ra sha != 基线 sha_no_ra')
                        else:
                            info.append('G1-d --no-mid-ra == 基线 sha_no_ra')
                    except Exception as e:
                        bad.append('G1-d 基线不可解析: %s' % e)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    for x in info:
        print('[info] ' + x)
    if bad:
        for b in bad:
            print('[FAIL] ' + b)
        print('== G1 RA 两台阶 判据: RED (待 1c-3a/1c-3b) ==')
        return 1
    print('== G1 RA 两台阶 判据: PASS ==')
    return 0


if __name__ == '__main__':
    sys.exit(main())
