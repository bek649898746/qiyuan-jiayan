#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""check_opt_gate45 —— 路线 v3 Gate 4.5「简单 pass 窗口」判据（2026-12-20 虾米）。

对象：`srclib/opt_zh.jy` 新增三个 def-use/局部级 pass（不碰 IR 结构）：
  · 常量折（SCCP 局部）：`--no-cc`     · 局部复制传播：`--no-cp`     · 全局死删（活跃性 DCE）：`--no-gdce`
判据（每 pass 独立开关 + 正/反证 + 真实产物命中 + 输出可汇编）：
  1. 三个互不重叠的最小触发输入：全开时仅目标类命中（另两类 = 0）；
  2. `--no-<该 pass>`：目标类归零，且输出回退为「三 pass 全关」的基线（逐字节）；
  3. 全开输出可被 `asm_zh.exe` 汇编（rc=0）；
  4. 负控：全开目标类 > 0（不是永绿）；
  5. 真实产物：bench/loopsum.c 的 `-S --no-meta` 文本经新优化器，三 pass 至少各/总体命中（`[门45]` 计数 > 0），
     且全开输出能被 asm_zh 汇编。

用法: python -X utf8 scripts/check_opt_gate45.py [--cc qcc_zh_seed.exe]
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

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OPT_SRC = os.path.join(REPO, 'srclib', 'opt_zh.jy')
ASM = os.path.join(REPO, 'asm_zh.exe')

CASES = [
    ('常量折', 'cc',
     '_入口:\n.Lback:\n    移动 r0, 0\n    测试 r0, r0\n    为零跳 .Lback\n    返回\n'),
    ('局部复制', 'cp',
     '_入口:\n    移64 r2, r3\n    移64 r6, r2\n    比较64 r6, r6\n    返回\n'),
    ('全局死删', 'gdce',
     '_入口:\n    移动 r1, 9\n    移动 r3, 11\n    返回\n'),
]
NOFLAGS = {'cc': '--no-cc', 'cp': '--no-cp', 'gdce': '--no-gdce'}
ALLNO = ['--no-cc', '--no-cp', '--no-gdce']
FIELDS = {'cc': '常量折', 'cp': '局部复制', 'gdce': '全局死删'}


def run(args, cwd=REPO, env=None):
    r = subprocess.run(args, cwd=cwd, env=env, capture_output=True)
    return r.returncode, (r.stdout or b'') + (r.stderr or b'')


def counts(text):
    t = text.decode('utf-8', 'replace')
    m = re.search(r'\[门45\] 常量折 (\d+) / 局部复制 (\d+) / 全局死删 (\d+)', t)
    if not m:
        return None
    return {'cc': int(m.group(1)), 'cp': int(m.group(2)), 'gdce': int(m.group(3))}


def sha(p):
    return hashlib.sha256(io.open(p, 'rb').read()).hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(REPO, 'qcc_zh_seed.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(REPO, a.cc)
    w = tmp_dir('qcc_gate45')
    opt = os.path.join(w, 'opt_zh.exe')
    rc, out = run([cc, OPT_SRC, '-o', opt], w)
    if rc != 0:
        print('[RED] opt_zh 编译失败 rc=%d %r' % (rc, out[-200:]))
        return 1
    bad = []

    for name, key, body in CASES:
        src = os.path.join(w, 'c_%s.asm' % key)
        io.open(src, 'w', encoding='utf-8', newline='\n').write(body)
        # 全开
        o_all = os.path.join(w, 'c_%s.all.asm' % key)
        rc, out = run([opt, src, '-o', o_all, '--peep-only'])
        c_all = counts(out)
        if rc != 0 or not c_all:
            bad.append('%s: 全开 rc=%d / 计数缺失' % (name, rc))
            continue
        if c_all[key] <= 0:
            bad.append('%s: 负控失败（全开 %s 计数=0，永绿）' % (name, name))
        for k2 in FIELDS:
            if k2 != key and c_all[k2] != 0:
                bad.append('%s: 互不重叠失败（%s 计数=%d）' % (name, FIELDS[k2], c_all[k2]))
        # 关 该 pass
        o_off = os.path.join(w, 'c_%s.off.asm' % key)
        rc_off, out_off = run([opt, src, '-o', o_off, '--peep-only', NOFLAGS[key]])
        c_off = counts(out_off)
        if rc_off != 0 or not c_off or c_off[key] != 0:
            bad.append('%s: %s 后 目标类 未归零（rc=%d cnt=%s）' % (name, NOFLAGS[key], rc_off, c_off))
        # 三 全关 基线
        o_base = os.path.join(w, 'c_%s.base.asm' % key)
        rc_b, out_b = run([opt, src, '-o', o_base, '--peep-only'] + ALLNO)
        c_b = counts(out_b)
        if rc_b != 0 or not c_b or any(c_b.values()):
            bad.append('%s: 三全关 基线 异常（rc=%d cnt=%s）' % (name, rc_b, c_b))
        if os.path.exists(o_off) and os.path.exists(o_base) and sha(o_off) != sha(o_base):
            bad.append('%s: %s 后 输出 != 三全关 基线（隔离不净）' % (name, NOFLAGS[key]))
        # 全开 输出 可 被 asm_zh 汇编
        exe = os.path.join(w, 'c_%s.exe' % key)
        ra, oa = run([ASM, o_all, '-o', exe])
        if ra != 0:
            bad.append('%s: 全开 输出 asm_zh 汇编失败 rc=%d %r' % (name, ra, oa[-120:]))
        print('%-8s 全开=%s 关=%s 汇编rc=%d' % (name, c_all, NOFLAGS[key], ra))

    # 真实产物：loopsum.c 的 -S --no-meta 文本
    ls = os.path.join(REPO, 'bench', 'loopsum.c')
    if os.path.exists(ls):
        asmout = os.path.join(w, 'ls.asm')
        # C (6b0902bc7) 起 -S 默认走 DCE ⟹ 本判据要的全量 runtime 文本需 QCC_NO_DCE=1（qcc 既有开关）
        _env = dict(os.environ); _env['QCC_NO_DCE'] = '1'
        rc, out = run([cc, ls, '-S', '--no-meta', '-o', asmout], w, env=_env)
        txt = asmout + '.asm'
        if rc != 0 or not os.path.exists(txt):
            bad.append('真实产物: -S --no-meta 失败 rc=%d' % rc)
        else:
            o_real = os.path.join(w, 'ls.opt.asm')
            rc2, out2 = run([opt, txt, '-o', o_real, '--peep-only'])
            c2 = counts(out2)
            if rc2 != 0 or not c2:
                bad.append('真实产物: 优化器 rc=%d / 缺 [门45] 计数' % rc2)
            else:
                if c2['cc'] <= 0 or c2['cp'] <= 0 or c2['gdce'] <= 0:
                    bad.append('真实产物: 三 pass 未全部命中 %s' % c2)
                print('真实产物 loopsum (-S --no-meta): %s' % c2)
                rexe = os.path.join(w, 'ls.exe')
                ra, oa = run([ASM, o_real, '-o', rexe])
                if ra != 0:
                    bad.append('真实产物: asm_zh 汇编失败 rc=%d' % ra)

    if bad:
        print('[RED] Gate 4.5 判据:')
        for b in bad:
            print('  - ' + b)
        return 1
    print('== Gate 4.5 简单 pass 窗口 判据: PASS（3 pass 独立开关 + 互不重叠 + 反证回退 + 真实产物命中 + 可汇编）==')
    return 0


if __name__ == '__main__':
    sys.exit(main())
