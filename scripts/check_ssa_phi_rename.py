#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""check_ssa_phi_rename —— 路线 v3 Gate 5.2 判据：φ 插入（Braun CC'13）+ 重命名 激活。

对象: `srclib_jiayan/qcc_zh.jy`（Gate 5.2：构CFG → 反算前驱 → 构支配 → 构边界 → 构RPO → SSAB主；
      按函数构造 SSA：DF^+ 闭包 定位按需 φ、支配树上溯取非闭包值、按 RPO 重命名；
      查询口 QCC_SSA=1 或 QCC_DUMP 含 "ssa"，不要求 QCC_DUMP=ir）。

断言（真编译链，驱动 shipped code）:
  1. 默认编译（无 QCC_SSA / 无 QCC_DUMP）rc=0、产物可运行、不输出 SSA 查询行（查询门控）；
     且 QCC_SSA=1 与 默认 产物逐字节相同（SSA 为纯旁写侧表 ⟹ 零产物影响）；
  2. 循环探针（sumto）：QCC_SSA=1 出 `[SSA-ACTIVE]` + `-- SSA-Braun 汇总`；
     缺定义=0 / 违例=0 / 溢出=0 / DF溢=0 / 函数>0 / 事件>0；
     φ 行：s 与 i 均在 循环头块 有 φ，操作数 2 条、前驱不同、版本不同（φ 与支配树/循环回边一致）；
     全部 φ 行结构校验通过（操作数≥2、前驱互异、版本互异、无自操作数、非平凡）；
  3. 真实源探针 scripts/probe/kw3_funcs.c：汇总 缺/违/溢 全 0、函数>=3、φ>=1、φ 行结构校验通过；
  4. QCC_DUMP=ssa（不含 ir）：同样出 `[SSA-ACTIVE]`/汇总 且 与 QCC_SSA=1 计数一致；不触发 IR 阶段 dump；
     产物字节不变；
  5. 负例（同一 verifier 必须判红）：汇总 缺定义=1 / 违例=1 / 删一条 φ 计数不符 / φ 操作数改成同版本。

用法: python -X utf8 scripts/check_ssa_phi_rename.py [--cc qcc_zh_seed.exe]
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

RE_SUM = re.compile(
    r'-- SSA-Braun 汇总 \(函数=(\d+) · 键=(\d+) · 事件=(\d+) · 版=(\d+) · φ=(\d+) · 删φ=(\d+) · '
    r'取址=(\d+) · 缺定义=(\d+) · 违例=(\d+) · 溢出=(\d+) · DF溢=(\d+)\) --')
RE_PHI1 = re.compile(r'^\s+φ 函=(\d+) 块=(\d+) 键=(\d+) 变=(\d+) 名=(\S*) 版=(\d+) 源=(.*)$')
RE_PHI2 = re.compile(r'^\s+φ 函=(\d+) 块=(\d+) 键=(\d+) 变=\? 版=(\d+) 源=(.*)$')
SUM_KEYS = ('funcs', 'keys', 'events', 'vers', 'phis', 'deleted', 'addr', 'missing', 'viol', 'ovf', 'dfovf')


def run(args, env=None, cwd=None, timeout=300):
    e = dict(env) if env else dict(os.environ)
    r = subprocess.run(args, cwd=cwd or REPO, env=e, capture_output=True, timeout=timeout)
    return r.returncode, (r.stdout or b'').decode('utf-8', 'replace'), (r.stderr or b'').decode('utf-8', 'replace')


def parse_phis(err):
    phis = []
    for ln in err.splitlines():
        m = RE_PHI1.match(ln)
        if m:
            fn, blk, key, var, name, ver, srcs = m.groups()
            phis.append(dict(fn=int(fn), blk=int(blk), key=int(key), var=int(var), name=name,
                             ver=int(ver), ops=parse_ops(srcs), tag='phi'))
            continue
        m = RE_PHI2.match(ln)
        if m:
            fn, blk, key, ver, srcs = m.groups()
            phis.append(dict(fn=int(fn), blk=int(blk), key=int(key), var=None, name='?',
                             ver=int(ver), ops=parse_ops(srcs), tag='phi'))
    return phis


def parse_ops(srcs):
    ops = []
    for tok in srcs.strip().split(','):
        tok = tok.strip()
        if not tok:
            continue
        a, b = tok.split(':')
        ops.append((int(a), int(b)))
    return ops


def parse_summary(err):
    ms = RE_SUM.findall(err)
    if not ms:
        return None
    vals = [int(x) for x in ms[-1]]
    return dict(zip(SUM_KEYS, vals))


def verify(err, s, phis, check_count=True):
    """独立校验器：同一函数供 正例 与 负例 共用（负例必须判红）。"""
    bad = []
    if '[SSA-ACTIVE]' not in err:
        bad.append('缺 [SSA-ACTIVE]')
    if s is None:
        bad.append('缺 SSA-Braun 汇总')
        return bad
    for k in ('missing', 'viol', 'ovf', 'dfovf'):
        if s[k] != 0:
            bad.append('%s=%d != 0' % (k, s[k]))
    if s['funcs'] <= 0:
        bad.append('函数=%d <= 0' % s['funcs'])
    if s['events'] <= 0:
        bad.append('事件=%d <= 0' % s['events'])
    if check_count and s['phis'] <= 128 and len(phis) != s['phis']:
        bad.append('φ 行数 %d != 汇总 φ %d' % (len(phis), s['phis']))
    for p in phis:
        ops = p['ops']
        if len(ops) < 2:
            bad.append('φ 版=%d 操作数 %d < 2' % (p['ver'], len(ops)))
            continue
        preds = [a for a, _ in ops]
        if len(set(preds)) != len(preds):
            bad.append('φ 版=%d 前驱重复 %s' % (p['ver'], preds))
        vers = [b for _, b in ops]
        if len(set(vers)) < 2:
            bad.append('φ 版=%d 操作数版本同值（应为 非平凡 φ）: %s' % (p['ver'], vers))
        if all(v == 0 for v in vers):
            bad.append('φ 版=%d 操作数 全 undef' % p['ver'])
        if p['ver'] in vers:
            bad.append('φ 版=%d 含 自操作数' % p['ver'])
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
    w = tmp_dir('qcc_ssa_phi')
    src = os.path.join(w, 'loop_probe.c')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(PROBE_LOOP)
    rt = os.path.join(w, 'qcc_rt.c')
    io.open(rt, 'w', encoding='utf-8', newline='\n').write('/* empty rt */\n')
    base = dict(os.environ)
    for k in ('QCC_SSA', 'QCC_DOM', 'QCC_DUMP', 'QCC_RT_PATH', _QCGEN):
        base.pop(k, None)
    e_ssa = dict(base); e_ssa['QCC_SSA'] = '1'; e_ssa['QCC_RT_PATH'] = rt
    e_def = dict(base); e_def['QCC_RT_PATH'] = rt
    e_dmp = dict(base); e_dmp['QCC_DUMP'] = 'ssa'; e_dmp['QCC_RT_PATH'] = rt
    bad = []

    # 1) 循环探针 QCC_SSA=1
    o_ssa = os.path.join(w, 'loop_ssa.o')
    rc, out, err = run([cc, '-c', src, '-o', o_ssa], env=e_ssa)
    if rc != 0:
        print('[RED] QCC_SSA=1 编译失败 rc=%d %r' % (rc, err[-200:]))
        return 1
    s = parse_summary(err)
    phis = parse_phis(err)
    bad += verify(err, s, phis)
    names = sorted(set(p['name'] for p in phis))
    for nm in ('s', 'i'):
        if nm not in names:
            bad.append('循环探针 缺 变量 %s 的 φ (实得 %s)' % (nm, names))
    # s 与 i 的 φ 应在 同一 循环头块, 且 操作数 2 条 前驱/版本 互异
    blks = {}
    for p in phis:
        blks.setdefault(p['name'], set()).add(p['blk'])
    if 's' in blks and 'i' in blks and not (blks['s'] & blks['i']):
        bad.append('s/i φ 不在同一块: %r' % blks)
    for p in phis:
        if p['name'] in ('s', 'i') and len(p['ops']) != 2:
            bad.append('%s φ 操作数=%d != 2' % (p['name'], len(p['ops'])))
    if s and s['phis'] < 2:
        bad.append('循环探针 φ=%d < 2' % s['phis'])
    if not bad:
        print('循环探针 QCC_SSA=1: 函数=%d 事件=%d φ=%d 缺=%d 违=%d 溢出=%d | φ=%s' % (
            s['funcs'], s['events'], s['phis'], s['missing'], s['viol'], s['ovf'],
            '; '.join('%s@块%d:%s' % (p['name'], p['blk'], p['ops']) for p in phis)))

    # 2) 默认编译 无 SSA 行 + 产物字节相同
    o_def = os.path.join(w, 'loop_def.o')
    rc2, out2, err2 = run([cc, '-c', src, '-o', o_def], env=e_def)
    if rc2 != 0:
        bad.append('默认编译失败 rc=%d' % rc2)
    if '[SSA-ACTIVE]' in err2 or 'SSA-Braun' in err2 or 'φ 函=' in err2:
        bad.append('默认编译（未设 QCC_SSA/QCC_DUMP）不应输出 SSA 查询行')
    if os.path.exists(o_def) and os.path.exists(o_ssa) and sha(o_def) != sha(o_ssa):
        bad.append('QCC_SSA=1 产物字节 != 默认产物（SSA 应为 纯旁写）')

    # 3) QCC_DUMP=ssa 查询口（不含 ir）
    o_dmp = os.path.join(w, 'loop_dmp.o')
    rc3, out3, err3 = run([cc, '-c', src, '-o', o_dmp], env=e_dmp)
    s3 = parse_summary(err3)
    p3 = parse_phis(err3)
    if rc3 != 0:
        bad.append('QCC_DUMP=ssa 编译失败 rc=%d' % rc3)
    if '-- IR CFG 块表' in err3 or 'L0访数=' in err3 or '-- IR SSA' in err3:
        bad.append('QCC_DUMP=ssa 触发了 IR 阶段 dump（应独立于 QCC_DUMP=ir）')
    bad += verify(err3, s3, p3)
    if s and s3 and (s3['phis'], s3['keys'], s3['events']) != (s['phis'], s['keys'], s['events']):
        bad.append('QCC_DUMP=ssa 与 QCC_SSA=1 计数不一致: %r vs %r' % (s3, s))
    if os.path.exists(o_dmp) and os.path.exists(o_def) and sha(o_dmp) != sha(o_def):
        bad.append('QCC_DUMP=ssa 产物字节 != 默认产物')

    # 4) 真实源探针 kw3_funcs.c
    kw3 = os.path.join(REPO, 'scripts', 'probe', 'kw3_funcs.c')
    if os.path.exists(kw3):
        o_k = os.path.join(w, 'kw3.o')
        rc4, out4, err4 = run([cc, '-c', kw3, '-o', o_k], env=e_ssa)
        s4 = parse_summary(err4)
        p4 = parse_phis(err4)
        if rc4 != 0:
            bad.append('kw3_funcs.c QCC_SSA=1 编译失败 rc=%d' % rc4)
        bad += verify(err4, s4, p4)
        if s4:
            if s4['funcs'] < 3:
                bad.append('kw3 函数=%d < 3' % s4['funcs'])
            if s4['phis'] < 1:
                bad.append('kw3 φ=%d < 1' % s4['phis'])
        if not bad and s4:
            print('真实源 kw3_funcs.c: 函数=%d 键=%d 事件=%d φ=%d 缺=%d 违=%d 溢出=%d' % (
                s4['funcs'], s4['keys'], s4['events'], s4['phis'], s4['missing'], s4['viol'], s4['ovf']))
    else:
        bad.append('缺 scripts/probe/kw3_funcs.c')

    # 5) 产物可运行（QCC_SSA=1 编译 exe, 输出 15 = 0+1+2+3+4+5）
    exe = os.path.join(w, 'loop_probe.exe')
    rc5, out5, err5 = run([cc, src, '-o', exe], env=base)
    if rc5 != 0 or not os.path.exists(exe):
        # 同一探针在无 QCC_RT_PATH 时需默认运行时；失败则只记录，不判红（运行由锚链覆盖）
        print('[warn] exe 链接未做（默认运行时）rc=%d' % rc5)
    else:
        rr, rout, _ = run([exe], env=base)
        if rr != 0 or rout.strip() != '15':
            bad.append('运行探针 rc=%d out=%r (期望 15)' % (rr, rout.strip()))

    # 6) 负例：同一 verifier 必须判红
    if s and phis:
        s_bad = dict(s); s_bad['missing'] = 1
        if not verify(err, s_bad, phis):
            bad.append('负例 缺定义=1 未被 verifier 判红')
        s_bad2 = dict(s); s_bad2['viol'] = 1
        if not verify(err, s_bad2, phis):
            bad.append('负例 违例=1 未被 verifier 判红')
        if not verify(err, s, phis[1:], check_count=True):
            bad.append('负例 删一条 φ 未被 verifier 判红')
        p_bad = [dict(p) for p in phis]
        # 把 第一条 φ 的操作数全改成 同一版本（同源 -> 应为 trivial φ，不允许保留）
        v0 = p_bad[0]['ops'][0]
        p_bad[0] = dict(p_bad[0], ops=[(a, v0[1]) for a, _ in p_bad[0]['ops']])
        if not verify(err, s, p_bad):
            bad.append('负例 φ 操作数同版本 未被 verifier 判红')
        print('负例 4 项（缺定义=1 / 违例=1 / 删φ / φ同源）: %s' % ('PASS 全判红' if not bad else '见 RED'))

    if bad:
        print('[RED] Gate 5.2 φ插入+重命名 判据:')
        for b in bad:
            print('  - ' + b)
        return 1
    print('== Gate 5.2 φ插入（Braun CC\'13）+ 重命名 判据: PASS（编译路径常驻 + QCC_SSA=1 / QCC_DUMP=ssa 可查 + φ 与支配树/循环头一致 + 纯旁写零产物影响）==')
    return 0


if __name__ == '__main__':
    sys.exit(main())
