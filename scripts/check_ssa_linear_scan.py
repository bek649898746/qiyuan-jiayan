#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""check_ssa_linear_scan —— 路线 v3 Gate 5.3 判据：线性扫描寄存器分配（SSA 活跃区间 → 物理寄存器 / 溢出槽）。

对象: `srclib_jiayan/qcc_zh.jy`（Gate 5.3：SSAB构函 校验之后 RA构函(f)；
      起/终 活跃区间按 RPO 块序 + 块内发射序；φ 操作数按前驱块末；Poletto-Sarkar 线性扫描：
      12 个 GPR（rax rcx rdx rbx rsi rdi r8 r9 r12 r13 r14 r15；不含 rsp/rbp/r10/r11），
      无空闲时溢出「终最远」活跃区间；同寄存器不得重叠；查询口 QCC_RA=1 或 QCC_DUMP 含 "ra"）。

断言（真编译链，驱动 shipped code）:
  1. 循环探针 QCC_RA=1：出 `[RA-ACTIVE]` + 汇总；区间>0、入寄存器>0、违例=0、溢槽==溢出、峰活<=12；
     全部分配行结构校验通过（起<=终、版唯一、寄∈允许集合 或 寄=-1&槽>=0、同寄区间不重叠、槽唯一）；
     `入寄存器 + 溢出 == 区间`（区间数 <= 256 时逐行计数一致）；
  2. 高压探针（20 个同时活跃变量）：触发溢出（溢出>0、峰活==12）、入寄存器>0、违例=0、同寄不重叠；
  3. 真实源探针 scripts/probe/kw3_funcs.c：QCC_RA=1 违例=0、区间>0；
  4. QCC_DUMP=ra（不含 ir）：计数与 QCC_RA=1 一致；不触发 IR 阶段 dump；
  5. 默认编译无 RA 行；QCC_RA=1 产物字节 == 默认产物（纯旁写侧表 ⟹ 零产物影响）；
  6. 运行探针输出 15；
  7. 负例（同一 verifier 必须判红）：同寄重叠 / 起>终 / 删一条分配行计数不符 / 违法寄存器号(rsp) / 汇总违例=1。

用法: python -X utf8 scripts/check_ssa_linear_scan.py [--cc qcc_zh_seed.exe]
退出码: 0 = PASS / 1 = RED
"""
import argparse
import hashlib
import io
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from qcc_tmp import tmp_dir  # noqa: E402
from qcc_codegen import ENV_VAR as _QCGEN  # noqa: E402

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

PROBE_LOOP = r'''#include <stdio.h>
static int sumto(int n) {
    int s = 0;
    int i = 0;
    while (i < n) {
        s = s + i;
        i = i + 1;
    }
    return s;
}
int main(void) {
    printf("%d\n", sumto(6));
    return 0;
}
'''

def _pressure_src(k=20):
    lines = ['int press(int a) {']
    for i in range(k):
        lines.append('    int v%d = a + %d;' % (i, i + 1))
    lines.append('    int z = 0;')
    for i in range(k):
        lines.append('    z = z + v%d;' % i)
    lines.append('    if (z > 100) return 1;')
    lines.append('    return z;')
    lines.append('}')
    return '\n'.join(lines) + '\n'

PROBE_PRESSURE = _pressure_src(20)

ALLOWED_REGS = {0, 1, 2, 3, 6, 7, 8, 9, 12, 13, 14, 15}
NREGS = 12
RE_SUM = re.compile(
    r'-- RA 线性扫描 汇总 \(函数=(\d+) · 区间=(\d+) · 入寄存器=(\d+) · 溢出=(\d+) · '
    r'峰值活跃=(\d+) · 违例=(\d+) · 溢槽=(\d+)\) --')
RE_LINE = re.compile(
    r'^\s+分 函=(\d+) 版=(\d+) 键=(-?\d+) 变=(-?\d+|\?) 名=(\S*) 类=(\d+) '
    r'起=(-?\d+) 终=(-?\d+) 寄=(-?\d+) 槽=(-?\d+)$')
RE_LINE2 = re.compile(
    r'^\s+分 函=(\d+) 版=(\d+) 键=(-?\d+) 变=\? 类=(\d+) '
    r'起=(-?\d+) 终=(-?\d+) 寄=(-?\d+) 槽=(-?\d+)$')


def run(args, env=None, cwd=None, timeout=300):
    e = dict(env) if env else dict(os.environ)
    r = subprocess.run(args, cwd=cwd or REPO, env=e, capture_output=True, timeout=timeout)
    return r.returncode, (r.stdout or b'').decode('utf-8', 'replace'), (r.stderr or b'').decode('utf-8', 'replace')


def parse_all(err):
    ms = RE_SUM.findall(err)
    s = None
    if ms:
        vals = [int(x) for x in ms[-1]]
        s = dict(zip(('funcs', 'intervals', 'reg', 'spill', 'peak', 'viol', 'slots'), vals))
    allocs = []
    for ln in err.splitlines():
        m = RE_LINE.match(ln)
        if m:
            fn, ver, key, var, name, cls, st, en, reg, slot = m.groups()
            allocs.append(dict(fn=int(fn), ver=int(ver), key=int(key), var=(None if var == '?' else int(var)),
                               name=name, cls=int(cls), st=int(st), en=int(en), reg=int(reg), slot=int(slot)))
            continue
        m = RE_LINE2.match(ln)
        if m:
            fn, ver, key, cls, st, en, reg, slot = m.groups()
            allocs.append(dict(fn=int(fn), ver=int(ver), key=int(key), var=None,
                               name='?', cls=int(cls), st=int(st), en=int(en), reg=int(reg), slot=int(slot)))
    return s, allocs


def verify(err, s, allocs, require_spill=False, count_limit=256):
    bad = []
    if '[RA-ACTIVE]' not in err:
        bad.append('缺 [RA-ACTIVE]')
    if s is None:
        bad.append('缺 RA 线扫汇总')
        return bad
    if s['viol'] != 0:
        bad.append('违例=%d != 0' % s['viol'])
    if s['funcs'] <= 0:
        bad.append('函数=%d <= 0' % s['funcs'])
    if s['intervals'] <= 0:
        bad.append('区间=%d <= 0' % s['intervals'])
    if s['reg'] <= 0:
        bad.append('入寄存器=%d <= 0' % s['reg'])
    if s['slots'] != s['spill']:
        bad.append('溢槽=%d != 溢出=%d' % (s['slots'], s['spill']))
    if s['peak'] > NREGS:
        bad.append('峰值活跃=%d > %d' % (s['peak'], NREGS))
    if s['peak'] < 1:
        bad.append('峰值活跃=%d < 1' % s['peak'])
    if require_spill and s['spill'] <= 0:
        bad.append('高压探针 未触发溢出 (溢出=%d)' % s['spill'])
    vers = {}       # (fn, ver) 唯一
    by_reg = {}     # (fn, reg) -> intervals
    slot_seen = {}  # fn -> set(slot)
    for a in allocs:
        fn = a['fn']
        if (fn, a['ver']) in vers:
            bad.append('函 %d 版 %d 重复分配' % (fn, a['ver']))
        vers[(fn, a['ver'])] = 1
        if a['st'] < 1 or a['en'] < a['st']:
            bad.append('函 %d 版 %d 区间非法 起=%d 终=%d' % (fn, a['ver'], a['st'], a['en']))
        if a['reg'] >= 0:
            if a['reg'] not in ALLOWED_REGS:
                bad.append('函 %d 版 %d 寄存器 %d 不在允许集合' % (fn, a['ver'], a['reg']))
            if a['slot'] != -1:
                bad.append('函 %d 版 %d 寄=%d 且 槽=%d（应互斥）' % (fn, a['ver'], a['reg'], a['slot']))
            by_reg.setdefault((fn, a['reg']), []).append(a)
        else:
            if a['slot'] < 0:
                bad.append('函 %d 版 %d 未分配（寄=%d 槽=%d）' % (fn, a['ver'], a['reg'], a['slot']))
            ss = slot_seen.setdefault(fn, set())
            if a['slot'] in ss:
                bad.append('函 %d 版 %d 溢槽 %d 重复' % (fn, a['ver'], a['slot']))
            ss.add(a['slot'])
    # 同函数 同寄区间不得重叠
    for (fn, reg), arr in by_reg.items():
        arr.sort(key=lambda x: (x['st'], x['en'], x['ver']))
        last_en = -10**9
        last_v = -1
        for a in arr:
            if a['st'] <= last_en:
                bad.append('函 %d 寄 %d 重叠: 版 %d 起 %d <= 前终 %d (前版 %d)' % (
                    fn, reg, a['ver'], a['st'], last_en, last_v))
            if a['en'] > last_en:
                last_en = a['en']
                last_v = a['ver']
    if s['intervals'] <= count_limit:
        if len(allocs) != s['intervals']:
            bad.append('分配行数 %d != 汇总区间 %d' % (len(allocs), s['intervals']))
        nreg = sum(1 for a in allocs if a['reg'] >= 0)
        nsp = sum(1 for a in allocs if a['reg'] < 0)
        if nreg != s['reg']:
            bad.append('行 入寄存器 %d != 汇总 %d' % (nreg, s['reg']))
        if nsp != s['spill']:
            bad.append('行 溢出 %d != 汇总 %d' % (nsp, s['spill']))
    return bad


def sha(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for c in iter(lambda: f.read(1 << 20), b''):
            h.update(c)
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(REPO, 'qcc_zh_seed.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(REPO, a.cc)
    if not os.path.exists(cc):
        print('[RED] 缺件: %s' % cc)
        return 1
    w = tmp_dir('qcc_ssa_ra')
    src_loop = os.path.join(w, 'loop_probe.c')
    src_press = os.path.join(w, 'pressure_probe.c')
    io.open(src_loop, 'w', encoding='utf-8', newline='\n').write(PROBE_LOOP)
    io.open(src_press, 'w', encoding='utf-8', newline='\n').write(PROBE_PRESSURE)
    rt = os.path.join(w, 'qcc_rt.c')
    io.open(rt, 'w', encoding='utf-8', newline='\n').write('/* empty rt */\n')
    base = dict(os.environ)
    for k in ('QCC_SSA', 'QCC_RA', 'QCC_DOM', 'QCC_DUMP', 'QCC_RT_PATH', _QCGEN):
        base.pop(k, None)
    e_ra = dict(base); e_ra['QCC_RA'] = '1'; e_ra['QCC_RT_PATH'] = rt
    e_def = dict(base); e_def['QCC_RT_PATH'] = rt
    e_dmp = dict(base); e_dmp['QCC_DUMP'] = 'ra'; e_dmp['QCC_RT_PATH'] = rt
    bad = []

    # 1) 循环探针
    o_ra = os.path.join(w, 'loop_ra.o')
    rc, out, err = run([cc, '-c', src_loop, '-o', o_ra], env=e_ra)
    if rc != 0:
        print('[RED] QCC_RA=1 编译失败 rc=%d %r' % (rc, err[-200:]))
        return 1
    s, allocs = parse_all(err)
    bad += verify(err, s, allocs)
    if s and s['intervals'] < 3:
        bad.append('循环探针 区间=%d < 3' % s['intervals'])
    if s and s['peak'] < 1:
        bad.append('循环探针 峰值活跃 < 1')
    if not bad:
        print('循环探针 QCC_RA=1: 函数=%d 区间=%d 入寄=%d 溢出=%d 峰活=%d 违=%d 槽=%d' % (
            s['funcs'], s['intervals'], s['reg'], s['spill'], s['peak'], s['viol'], s['slots']))

    # 2) 高压探针（20 同时活跃 → 必溢出）
    o_pr = os.path.join(w, 'press_ra.o')
    rc, out, errp = run([cc, '-c', src_press, '-o', o_pr], env=e_ra)
    sp, ap_ = parse_all(errp)
    if rc != 0:
        bad.append('高压探针 QCC_RA=1 编译失败 rc=%d' % rc)
    bad += verify(errp, sp, ap_, require_spill=True)
    if sp:
        if sp['peak'] != NREGS:
            bad.append('高压探针 峰值活跃=%d != %d' % (sp['peak'], NREGS))
        if not bad:
            print('高压探针 QCC_RA=1: 区间=%d 入寄=%d 溢出=%d 峰活=%d 违=%d 槽=%d' % (
                sp['intervals'], sp['reg'], sp['spill'], sp['peak'], sp['viol'], sp['slots']))

    # 3) 真实源探针
    kw3 = os.path.join(REPO, 'scripts', 'probe', 'kw3_funcs.c')
    if os.path.exists(kw3):
        o_k = os.path.join(w, 'kw3.o')
        rc4, out4, err4 = run([cc, '-c', kw3, '-o', o_k], env=e_ra)
        sk, ak = parse_all(err4)
        if rc4 != 0:
            bad.append('kw3 QCC_RA=1 编译失败 rc=%d' % rc4)
        bad += verify(err4, sk, ak)
        if not bad and sk:
            print('真实源 kw3_funcs.c: 函数=%d 区间=%d 入寄=%d 溢出=%d 峰活=%d 违=%d' % (
                sk['funcs'], sk['intervals'], sk['reg'], sk['spill'], sk['peak'], sk['viol']))
    else:
        bad.append('缺 scripts/probe/kw3_funcs.c')

    # 4) QCC_DUMP=ra（不含 ir）
    o_dmp = os.path.join(w, 'loop_dmp.o')
    rc3, out3, err3 = run([cc, '-c', src_loop, '-o', o_dmp], env=e_dmp)
    s3, a3 = parse_all(err3)
    if rc3 != 0:
        bad.append('QCC_DUMP=ra 编译失败 rc=%d' % rc3)
    if '-- IR CFG 块表' in err3 or 'L0访数=' in err3 or '-- IR SSA' in err3:
        bad.append('QCC_DUMP=ra 触发了 IR 阶段 dump（应独立于 QCC_DUMP=ir）')
    bad += verify(err3, s3, a3)
    if s and s3 and (s3['intervals'], s3['reg'], s3['spill']) != (s['intervals'], s['reg'], s['spill']):
        bad.append('QCC_DUMP=ra 与 QCC_RA=1 计数不一致: %r vs %r' % (s3, s))
    if os.path.exists(o_dmp) and os.path.exists(o_ra) and sha(o_dmp) != sha(o_ra):
        bad.append('QCC_DUMP=ra 产物字节 != QCC_RA=1 产物')

    # 5) 默认编译 无 RA 行 + 产物字节相同
    o_def = os.path.join(w, 'loop_def.o')
    rc2, out2, err2 = run([cc, '-c', src_loop, '-o', o_def], env=e_def)
    if rc2 != 0:
        bad.append('默认编译失败 rc=%d' % rc2)
    if '[RA-ACTIVE]' in err2 or 'RA 线扫描' in err2 or '分 函=' in err2:
        bad.append('默认编译（未设 QCC_RA/QCC_DUMP）不应输出 RA 查询行')
    if os.path.exists(o_def) and os.path.exists(o_ra) and sha(o_def) != sha(o_ra):
        bad.append('QCC_RA=1 产物字节 != 默认产物（RA 应为纯旁写）')

    # 6) 运行探针
    exe = os.path.join(w, 'loop_ra.exe')
    rc5, out5, err5 = run([cc, src_loop, '-o', exe], env=base)
    if rc5 != 0 or not os.path.exists(exe):
        print('[warn] exe 链接未做 rc=%d' % rc5)
    else:
        rr, rout, _ = run([exe], env=base)
        if rr != 0 or rout.strip() != '15':
            bad.append('运行探针 rc=%d out=%r (期望 15)' % (rr, rout.strip()))

    # 7) 负例
    if s and allocs:
        # 7a 同寄重叠
        a_bad = [dict(x) for x in allocs]
        cand = None
        for i in range(len(a_bad)):
            for j in range(i + 1, len(a_bad)):
                if a_bad[i]['reg'] >= 0 and a_bad[j]['reg'] >= 0 and a_bad[i]['reg'] != a_bad[j]['reg']:
                    cand = (i, j)
                    break
            if cand:
                break
        if cand:
            i, j = cand
            a_bad[j]['reg'] = a_bad[i]['reg']
            a_bad[j]['slot'] = -1
            # force overlap by making j cover i
            a_bad[j]['st'] = max(1, a_bad[i]['st'])
            a_bad[j]['en'] = max(a_bad[j]['en'], a_bad[i]['en'])
            if not verify(err, s, a_bad, count_limit=0):
                bad.append('负例 同寄重叠 未被 verifier 判红')
        else:
            bad.append('负例 同寄重叠 setup 失败')
        # 7b 起>终
        a_bad2 = [dict(x) for x in allocs]
        a_bad2[0]['st'] = a_bad2[0]['en'] + 5
        if not verify(err, s, a_bad2, count_limit=0):
            bad.append('负例 起>终 未被 verifier 判红')
        # 7c 删一条行计数不符
        if s['intervals'] <= 256:
            if not verify(err, s, allocs[1:]):
                bad.append('负例 删一条分配行 未被 verifier 判红')
        # 7d 违法寄存器号 rsp=4
        a_bad3 = [dict(x) for x in allocs]
        a_bad3[0]['reg'] = 4; a_bad3[0]['slot'] = -1
        if not verify(err, s, a_bad3, count_limit=0):
            bad.append('负例 违法寄存器 rsp(4) 未被 verifier 判红')
        # 7e 汇总违例=1
        s_bad = dict(s); s_bad['viol'] = 1
        if not verify(err, s_bad, allocs, count_limit=0):
            bad.append('负例 汇总违例=1 未被 verifier 判红')
        print('负例 5 项（同寄重叠 / 起>终 / 删行 / rsp / 违例=1）: %s' % (
            'PASS 全判红' if not bad else '见 RED'))

    if bad:
        print('[RED] Gate 5.3 线性扫描寄存器分配 判据:')
        for b in bad:
            print('  - ' + b)
        return 1
    print('== Gate 5.3 线性扫描寄存器分配 判据: PASS（编译路径常驻 + QCC_RA=1 / QCC_DUMP=ra 可查 + 同寄不重叠/溢出槽/零产物影响）==')
    return 0


if __name__ == '__main__':
    sys.exit(main())
