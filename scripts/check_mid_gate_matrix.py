#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""check_mid_gate_matrix —— P0-B / N1 门控·开关·统计·缓存键·fail-closed 矩阵判据（先红后绿）。

背景（施工表 v2 · N1 必改）：
  * 预建门（-c/-o）只判 `中端允(1)`（dce）⟹ `-O2 --no-mid-dce` 跳过 构CFG/SSAB/中端pass调度
    与 `[IR-STATS] mid` 统计（其余 pass 仍发射期运行）；
  * `中端提前` 入口 `中端允(32)==0 && 中端允(8)==0 返 0` ⟹ `--no-mid-promo --no-mid-licm` 时连
    gvn（位 4）也被误关；
  * `--cache` 键（号进）缺 `优化级 / 中端禁表 / 目标ELF / -g` ⟹ 跨 -O1/-O2 可误命中旧产物；
  * `中端死赋值` 未查 `SSAB 违/缺/溢/DF溢`（fail-closed 静态断言）。

断言（改前应 RED 的项即 N1 先红；改后全绿）：
  A. `-O2`：`[IR-STATS] mid opt=2 off=0` 行存在且 `hit>0`；MID 含 promo/licm/gvn/dce 命中；`[IR-STATS] mid rot` 行在；
     **逐 pass 统计字段** `dce=hit/reject rot=... gvn=... licm=... promo=...` 全在；
  B. `-O2 --no-mid-dce`：**仍有 `[IR-STATS] mid opt=2 off=1` 统计行**（预建门 = 任一 pass 开），
     dce 无 `死赋值`、其余 pass（promo/licm/gvn/rot）命中仍在；
  C. `-O2 --no-mid-promo --no-mid-licm`：**GVN 命中仍在**（gvn 与 promo/licm 正交），promo/licm 无命中；
  D. 单关：`--no-mid-gvn` / `--no-mid-licm` / `--no-mid-promo` / `--no-mid-rot` / `--no-mid-dce`
     各自只去对应 pass 的命中；
  E. `QCC_MID_OFF`：`gvn` ≡ `--no-mid-gvn` 字节；`all` ≡ `--no-mid-all` ≡ `-O1`；组合 env+CLI 叠加；
  F. `--cache` 键：同一源先 `-O1 --cache` 写缓存，再 `-O2 --cache` 必须 **不命中**（产物 == -O2 非缓存）；
     `-O2 --cache` 后 `-O2 --no-mid-promo --cache` 不命中；`-O2 --cache` 后 `-O2 -g --cache` 不命中；
  G. `-O2 --no-mid-all` == `-O1` 字节（基线）；
  H. 静态 fail-closed：主源 `中端死赋值` 函数体必须检查 SSAB 违/溢 + DF溢，且 SSAB 缺/违
     走 per-函数 fail-closed（`SSAB上缺/上违` 由 `SSAB构函` 导出；正常程序 全局 `SSAB总缺` 可非零，
     不可作全局闸）；`SSAB构函` 必须导出 `SSAB上缺 = 函缺`；
  I. `--repeat 2`：`-O2 --repeat 2` 产物 == `-O2`、两次 `[IR-STATS] mid` 均 `off=0`；
     `-O2 --no-mid-promo --repeat 2` 产物 == 单次、统计行 `off=32`（禁表进程级不串）；
  J. `--serve -O2`：同进程两次 `compile` 请求均 `ok:true`、两次产物一致且 == `-O2` 非 serve 产物。
退出码: 0 = PASS / 1 = RED
"""
import argparse
import hashlib
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from qcc_tmp import tmp_dir  # noqa: E402
from qcc_codegen import ENV_VAR as _QCGEN  # noqa: E402  # 唯一真源

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RT = os.path.join(REPO, 'srclib', 'qcc_rt.c')
MAIN_SRC = os.path.join(REPO, 'srclib_jiayan', 'qcc_zh.jy')

# 富探针：rot(r5) / dce(f) / promo(sum8) / licm(f8licm) / gvn(g8 白名单循环内重复纯整式)
SRC = r'''#include <stdio.h>
static unsigned int r5(unsigned int x) { return (x << 5) | (x >> 27); }
static int f(int a) { int t; t = a * 7 + 1; t = a + 3; return t; }
static long long sum8(long long n) { long long i, s = 0; for (i = 0; i < 300; i++) s += (i & 7) + n; return s + n; }
static long long f8licm(long long n) { long long i, s = 0; for (i = 0; i < 300; i++) s += (i & 7) + (n * 3 + n * 5); return s + n; }
static long long g8(long long n) {
    long long i, s = 0;
    for (i = 0; i < 300; i++) {
        long long t = (i * 3 + n) + (i * 3 + n);
        s += t + (i & 7);
    }
    return s;
}
int main(void) {
    unsigned int x = 0x12345678u;
    long long acc = 0;
    for (int i = 0; i < 100; i++) {
        x = r5(x + (unsigned int)f(i));
    }
    acc += sum8(1000000007LL) + f8licm(1000000009LL) + g8(12345LL);
    printf("%u %lld\n", x, acc);
    return 0;
}
'''


def sha(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        h.update(f.read())
    return h.hexdigest()


def base_env():
    env = dict(os.environ)
    env['QCC_RT_PATH'] = RT
    env['QCC_IR_STATS'] = '1'
    env['QCC_DBG_MID'] = '1'
    for k in ('QCC_MID_OFF', 'QCC_DUMP', _QCGEN):   # C1 (2026-12-28): 不写字面量 — 唯一真源 = qcc_codegen.ENV_VAR
        env.pop(k, None)
    return env


def mid_summary(err):
    for l in err.splitlines():
        if '[IR-STATS] mid opt=' in l:
            return l.strip()
    return ''


def compile_run(cc, src, flags, w, tag, env_extra=None):
    env = base_env()
    if env_extra:
        env.update(env_extra)
    exe = os.path.join(w, tag + '.exe')
    r = subprocess.run([cc] + flags + [src, '-o', exe], capture_output=True, env=env, cwd=w)
    err = (r.stderr or b'').decode('utf-8', 'replace')
    sha8 = sha(exe) if r.returncode == 0 and os.path.exists(exe) else ''
    return r.returncode, err, sha8


def mid_has(err, key):
    return any(('[MID]' in l and key in l) for l in err.splitlines())


def stat_has(err, key):
    return any(('[IR-STATS]' in l and key in l) for l in err.splitlines())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(REPO, 'qcc_zh_seed.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(REPO, a.cc)
    w = tmp_dir('qcc_midgate')
    src = os.path.join(w, 'gate.c')
    open(src, 'w', encoding='utf-8', newline='\n').write(SRC)
    bad = []

    # ---- A: -O2 基线 ----
    rc, e_o2, h_o2 = compile_run(cc, src, ['-O2'], w, 'o2')
    if rc != 0:
        bad.append('A: -O2 编译失败 rc=%d' % rc)
    ms = mid_summary(e_o2)
    if 'opt=2 off=0' not in ms or 'hit=0' in ms:
        bad.append('A: -O2 [IR-STATS] mid 缺/为0: %r' % ms)
    for k, nm in (('promo 开', 'promo'), ('licm hoist=', 'licm'), ('gvn', 'gvn'), ('死赋值', 'dce')):
        if not mid_has(e_o2, k):
            bad.append('A: -O2 缺 %s 命中（%r）' % (nm, k))
    if not stat_has(e_o2, 'mid rot'):
        bad.append('A: -O2 缺 [IR-STATS] mid rot 行')
    # N1: 逐 pass hit/reject 统计字段（dce/rot/gvn/licm/promo 各 hit/reject）
    import re as _re
    for pp in ('dce', 'rot', 'gvn', 'licm', 'promo'):
        if not _re.search(r'\b%s=\d+/\d+' % pp, ms):
            bad.append('A: -O2 [IR-STATS] mid 缺逐 pass 统计字段 %s=hit/reject: %r' % (pp, ms))

    # ---- B: --no-mid-dce 仍预建（统计行在）/dce 无/其余 pass 仍在 ----
    rc, e_nd, h_nd = compile_run(cc, src, ['-O2', '--no-mid-dce'], w, 'nd')
    ms_nd = mid_summary(e_nd)
    if 'opt=2 off=1' not in ms_nd:
        bad.append('B: -O2 --no-mid-dce 无 [IR-STATS] mid opt=2 off=1 统计行（预建门仍只判 dce 位）: %r' % ms_nd)
    if mid_has(e_nd, '死赋值'):
        bad.append('B: --no-mid-dce 仍有 dce 命中')
    for k, nm in (('promo 开', 'promo'), ('licm hoist=', 'licm'), ('gvn', 'gvn')):
        if not mid_has(e_nd, k):
            bad.append('B: --no-mid-dce 下 %s 命中消失（应仍发射期运行）' % nm)

    # ---- C: --no-mid-promo --no-mid-licm 下 GVN 仍命中 ----
    rc, e_npl, h_npl = compile_run(cc, src, ['-O2', '--no-mid-promo', '--no-mid-licm'], w, 'npl')
    if mid_has(e_npl, 'promo 开') or mid_has(e_npl, 'licm hoist='):
        bad.append('C: --no-mid-promo --no-mid-licm 仍有 promo/licm 命中')
    if not mid_has(e_npl, 'gvn'):
        bad.append('C: --no-mid-promo --no-mid-licm 下 GVN 命中消失（中端提前 入口门 误关 gvn）')
    if not h_npl or h_npl == h_o2:
        bad.append('C: --no-mid-promo --no-mid-licm 产物与 -O2 相同（应仍有 gvn/rot/dce 差）')

    # ---- D: 单关 ----
    for flag, gone, still in (('--no-mid-gvn', 'gvn', ('promo 开', 'licm hoist=', '死赋值')),
                              ('--no-mid-licm', 'licm hoist=', ('promo 开', 'gvn', '死赋值')),
                              ('--no-mid-promo', 'promo 开', ('licm hoist=', 'gvn', '死赋值')),
                              ('--no-mid-dce', '死赋值', ('promo 开', 'licm hoist=', 'gvn'))):
        rc, e, h = compile_run(cc, src, ['-O2', flag], w, 'sw_' + flag.strip('-'))
        if mid_has(e, gone):
            bad.append('D: %s 后仍见 %r 命中' % (flag, gone))
        for k in still:
            if not mid_has(e, k):
                bad.append('D: %s 后 %r 命中消失（单关串扰）' % (flag, k))
    rc, e, h = compile_run(cc, src, ['-O2', '--no-mid-rot'], w, 'sw_rot')
    if stat_has(e, 'mid rot'):
        bad.append('D: --no-mid-rot 后仍有 [IR-STATS] mid rot 命中')

    # ---- E: QCC_MID_OFF ----
    rc, e_off_g, h_off_g = compile_run(cc, src, ['-O2'], w, 'off_gvn', {'QCC_MID_OFF': 'gvn'})
    rc, e_cli_g, h_cli_g = compile_run(cc, src, ['-O2', '--no-mid-gvn'], w, 'cli_gvn')
    if not h_off_g or h_off_g != h_cli_g:
        bad.append('E: QCC_MID_OFF=gvn 与 --no-mid-gvn 产物不同')
    rc, e_off_all, h_off_all = compile_run(cc, src, ['-O2'], w, 'off_all', {'QCC_MID_OFF': 'all'})
    rc, e_cli_all, h_cli_all = compile_run(cc, src, ['-O2', '--no-mid-all'], w, 'cli_all')
    rc, e_o1, h_o1 = compile_run(cc, src, ['-O1'], w, 'o1')
    if not h_off_all or h_off_all != h_cli_all or h_cli_all != h_o1:
        bad.append('E: QCC_MID_OFF=all / --no-mid-all / -O1 三者字节不等')
    rc, e_both, h_both = compile_run(cc, src, ['-O2', '--no-mid-licm'], w, 'both', {'QCC_MID_OFF': 'gvn'})
    if mid_has(e_both, 'gvn') or mid_has(e_both, 'licm'):
        bad.append('E: env(gvn)+CLI(--no-mid-licm) 叠加后仍有 gvn/licm 命中')

    # ---- F: --cache 键（优化级 / 中端禁表 / -g）----
    def cache_seq(tag, pre_flags, post_flags):
        # 不删产物：产物即缓存本体（删产物按设计必 miss）；先同档再跑验「正例 hit」，再跨档验「不得 hit」
        out = os.path.join(w, 'c_%s.exe' % tag)
        for f in (out, out + '.qcckey'):
            if os.path.exists(f):
                os.remove(f)
        e0 = base_env()
        r1 = subprocess.run([cc] + pre_flags + ['--cache', src, '-o', out], capture_output=True, env=e0, cwd=w)
        if r1.returncode != 0:
            return None, 'pre rc=%d' % r1.returncode
        h1 = sha(out)
        r1b = subprocess.run([cc] + pre_flags + ['--cache', src, '-o', out], capture_output=True, env=e0, cwd=w)
        pos_hit = ('[CACHE] hit' in (r1b.stderr or b'').decode('utf-8', 'replace'))
        e1 = base_env()
        r2 = subprocess.run([cc] + post_flags + ['--cache', src, '-o', out], capture_output=True, env=e1, cwd=w)
        serr = (r2.stderr or b'').decode('utf-8', 'replace')
        hit = ('[CACHE] hit' in serr)
        h2 = sha(out) if r2.returncode == 0 else ''
        return (pos_hit, hit, h1, h2, serr), ''

    res, err = cache_seq('o1_o2', ['-O1'], ['-O2'])
    if not res:
        bad.append('F: --cache 序列失败 %s' % err)
    else:
        pos_hit, hit, h1, h2, serr = res
        if not pos_hit:
            bad.append('F: 同档 -O1 --cache 再跑未 hit（正例失败，缓存未生效）')
        if hit:
            bad.append('F: -O1 --cache 后 -O2 --cache 误命中（键缺 优化级）')
        if h2 != h_o2:
            bad.append('F: -O2 --cache 产物 != -O2 非缓存产物（疑似键撞/旧缓存复用）')
    res, err = cache_seq('off_promo', ['-O2'], ['-O2', '--no-mid-promo'])
    if res:
        pos_hit, hit, h1, h2, serr = res
        if not pos_hit:
            bad.append('F: 同档 -O2 --cache 再跑未 hit（正例失败）')
        if hit:
            bad.append('F: -O2 --cache 后 -O2 --no-mid-promo --cache 误命中（键缺 中端禁表）')
    res, err = cache_seq('g_flag', ['-O2'], ['-O2', '-g'])
    if res:
        pos_hit, hit, h1, h2, serr = res
        if not pos_hit:
            bad.append('F: 同档 -O2 --cache 再跑未 hit（正例失败）')
        if hit:
            bad.append('F: -O2 --cache 后 -O2 -g --cache 误命中（键缺 -g）')

    # ---- G: --no-mid-all == -O1 ----
    if h_cli_all and h_cli_all != h_o1:
        bad.append('G: -O2 --no-mid-all != -O1')

    # ---- K: -c 对象模式 同口径（预建门 / 统计 / --no-mid-all==-O1 / gvn 独立性）----
    def compile_c(flags, tag):
        env = base_env()
        out = os.path.join(w, 'k_%s.o' % tag)
        r = subprocess.run([cc] + flags + ['-c', src, '-o', out], capture_output=True, env=env, cwd=w)
        err = (r.stderr or b'').decode('utf-8', 'replace')
        hh = sha(out) if r.returncode == 0 and os.path.exists(out) else ''
        return r.returncode, err, hh

    rc_c2, e_c2, h_c2 = compile_c(['-O2'], 'o2')
    if rc_c2 != 0 or 'opt=2 off=0' not in mid_summary(e_c2):
        bad.append('K: -O2 -c 失败或无 opt=2 off=0 统计行')
    rc_cnd, e_cnd, h_cnd = compile_c(['-O2', '--no-mid-dce'], 'nd')
    if rc_cnd != 0 or 'opt=2 off=1' not in mid_summary(e_cnd):
        bad.append('K: -O2 --no-mid-dce -c 无 opt=2 off=1 统计行（-c 预建门）')
    rc_cna, _, h_cna = compile_c(['-O2', '--no-mid-all'], 'na')
    rc_co1, _, h_co1 = compile_c(['-O1'], 'o1')
    if not h_cna or h_cna != h_co1:
        bad.append('K: -O2 --no-mid-all -c != -O1 -c 字节')
    rc_cnpl, e_cnpl, h_cnpl = compile_c(['-O2', '--no-mid-promo', '--no-mid-licm'], 'npl')
    if mid_has(e_cnpl, 'promo 开') or mid_has(e_cnpl, 'licm hoist='):
        bad.append('K: -c --no-mid-promo --no-mid-licm 仍有 promo/licm 命中')
    if not mid_has(e_cnpl, 'gvn') or not h_cnpl or h_cnpl == h_c2:
        bad.append('K: -c --no-mid-promo --no-mid-licm 下 gvn 消失/产物同 -O2')

    # ---- I: --repeat 2（同进程连续编译：禁表/统计/产物 不串、可重入）----
    rc, e_rep, h_rep = compile_run(cc, src, ['-O2', '--repeat', '2'], w, 'rep_o2')
    if rc != 0 or not h_rep or h_rep != h_o2:
        bad.append('I: -O2 --repeat 2 失败或产物 != -O2（rc=%d hash=%s vs %s）' % (rc, h_rep[:8], h_o2[:8]))
    nms = [l for l in e_rep.splitlines() if '[IR-STATS] mid opt=' in l]
    if len(nms) < 2:
        bad.append('I: -O2 --repeat 2 只见 %d 行 [IR-STATS] mid（应 >=2 次编译统计）' % len(nms))
    if any('opt=2 off=0' not in l for l in nms):
        bad.append('I: -O2 --repeat 2 统计行 off 串扰: %r' % nms[:2])
    rc, e_rep2, h_rep2 = compile_run(cc, src, ['-O2', '--no-mid-promo', '--repeat', '2'], w, 'rep_npromo')
    rc_np, e_np, h_np = compile_run(cc, src, ['-O2', '--no-mid-promo'], w, 'np_single')
    if rc != 0 or not h_rep2 or h_rep2 != h_np:
        bad.append('I: -O2 --no-mid-promo --repeat 2 产物 != 单次 --no-mid-promo（禁表跨编译串扰）')
    nms2 = [l for l in e_rep2.splitlines() if '[IR-STATS] mid opt=' in l]
    if not nms2 or any('off=32' not in l for l in nms2):
        bad.append('I: -O2 --no-mid-promo --repeat 2 统计行 off!=32: %r' % nms2[:2])

    # ---- J: --serve 长驻（-O2：同进程两次请求 产物一致 == -O2）----
    import json as _json
    import queue as _queue
    import threading as _threading
    try:
        out_sv = os.path.join(w, 'serve_o2.exe')
        if os.path.exists(out_sv):
            os.remove(out_sv)
        sp = subprocess.Popen([cc, '-O2', '--serve'], cwd=w, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, env=base_env(), text=True, encoding='utf-8', errors='replace')
        sq = _queue.Queue()

        def _rd():
            for line in sp.stdout:
                sq.put(line.rstrip('\n'))

        def _rde():
            for _ in sp.stderr:
                pass
        _threading.Thread(target=_rd, daemon=True).start()
        _threading.Thread(target=_rde, daemon=True).start()

        def _send(obj):
            try:
                sp.stdin.write(_json.dumps(obj, ensure_ascii=False, separators=(',', ':')) + '\n')
                sp.stdin.flush()
                return sq.get(timeout=60)
            except Exception:
                return ''

        sv_hashes = []
        for k in range(2):
            if os.path.exists(out_sv):
                os.remove(out_sv)
            resp = _send({'cmd': 'compile', 'src': SRC, 'out': out_sv})
            if '"ok":true' not in (resp or '').replace(' ', ''):
                bad.append('J: -O2 --serve 第 %d 次 compile 未成功: %r' % (k + 1, (resp or '')[:160]))
                break
            sv_hashes.append(sha(out_sv))
        _send({'cmd': 'quit'})
        try:
            sp.wait(timeout=10)
        except Exception:
            sp.kill()
        if len(sv_hashes) == 2:
            if sv_hashes[0] != sv_hashes[1] or sv_hashes[0] != h_o2:
                bad.append('J: -O2 --serve 两次产物/与 -O2 不一致: %s %s vs %s' % (sv_hashes[0][:8], sv_hashes[1][:8], h_o2[:8]))
    except Exception as ex:
        bad.append('J: --serve 判据异常 %s' % ex)

    # ---- H: 静态 fail-closed 断言：中端死赋值/SSAB构函 必须查 SSAB 违/缺/溢/DF溢 ----
    # 口径（N1b）：全局闸 = SSAB总违/SSAB溢/DF溢；per-函数 缺/违 = SSAB构函 导出 SSAB上缺/SSAB上违
    # （正常程序 全局 SSAB总缺 可非零 —— per-函数 缺 是合法计数 ⟹ 不可作全局闸，必须 per-函数 fail-closed）
    # 中端死赋值 函数体 = 从定义首 到 下一个顶层函数定义（取 3200 字节窗；该函数 ~2.6KB）
    try:
        t = open(MAIN_SRC, encoding='utf-8').read()
        i = t.index('静 空 中端死赋值(空) {')
        body = t[i:i + 3200]
        for sym in ('SSAB总违', 'SSAB溢', 'DF溢'):
            if sym not in body:
                bad.append('H: 中端死赋值 未检查 %s（SSAB/DF 溢出 fail-closed 缺口）' % sym)
        if ('SSAB总缺' not in body) and ('SSAB上缺' not in body):
            bad.append('H: 中端死赋值 未检查 SSAB 缺（SSAB总缺/SSAB上缺 均缺）')
        if ('SSAB上违' not in body) and ('SSAB总违' not in body):
            bad.append('H: 中端死赋值 未检查 per-函数 SSAB 违')
        k = t.index('静 空 SSAB构函(整 f) {')
        sbody = t[k:k + 14000]
        if 'SSAB上缺 = 函缺' not in sbody:
            bad.append('H: SSAB构函 未导出 per-函数 缺 (SSAB上缺 = 函缺)')
    except Exception as ex:
        bad.append('H: 静态断言读取失败 %s' % ex)

    for b in bad:
        print('FAIL', b)
    print('== P0-B N1 门控/开关/缓存键/fail-closed 矩阵判据: %s ==' % ('PASS' if not bad else 'RED'))
    return 0 if not bad else 1


if __name__ == '__main__':
    sys.exit(main())
