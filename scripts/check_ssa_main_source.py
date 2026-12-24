#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""check_ssa_main_source —— 主源自编译 SSA 无缺定义判据（2026-12-23 虾米）。

背景（长期挂账 `QCC_SSA=1 缺定义=2`）：主源 `srclib_jiayan/qcc_zh.jy` 第 46771 行的
`QCC_DBG_BRS` 调试打印在块作用域之外引用了 `深W` / `根W`（二者直到 46774 的内层块才声明）。
SSA Braun 校验如实报 2 处「无到达定义」（函 1031 块 54224，键 629/630）。根因是**主源越界引用**，
修法：移除该调试行里的 `深W` / `根W`（不改 SSA 分析、不为 SSA 特判）。

判据（驱动 shipped 编译器真编译主源）：
  QCC_SSA=1 cc srclib_jiayan/qcc_zh.jy -c -o <tmp>
  ⟹ rc=0 · 汇总行存在 · 缺定义=0 · 违例=0 · 溢出=0 · DF溢=0 · 函数>=1000 · 事件>50000。
  旧主源（含越界引用）FAIL（缺定义=2）；新主源 PASS（缺定义=0，事件 76473→76471）。

用法: python -X utf8 scripts/check_ssa_main_source.py [--cc qcc_zh_seed.exe]
退出码: 0 = PASS / 1 = RED
"""
import argparse
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from qcc_tmp import tmp_dir  # noqa: E402
from qcc_codegen import ENV_VAR as _QCGEN  # noqa: E402

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(REPO, 'srclib_jiayan', 'qcc_zh.jy')
RE_SUM = re.compile(
    r'-- SSA-Braun 汇总 \(函数=(\d+) · 键=(\d+) · 事件=(\d+) · 版=(\d+) · φ=(\d+) · 删φ=(\d+) · '
    r'取址=(\d+) · 缺定义=(\d+) · 违例=(\d+) · 溢出=(\d+) · DF溢=(\d+)\) --')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(REPO, 'qcc_zh_seed.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(REPO, a.cc)
    env = dict(os.environ)
    env['QCC_SSA'] = '1'
    env['QCC_RT_PATH'] = os.path.join(REPO, 'srclib', 'qcc_rt.c')
    for k in (_QCGEN, 'QCC_TEST_BIN', 'QCC_RA', 'QCC_DOM', 'QCC_DUMP', 'QCC_IR_NOREC'):
        env.pop(k, None)
    w = tmp_dir('qcc_ssa_main')
    out = os.path.join(w, 'main.obj')
    r = subprocess.run([cc, SRC, '-c', '-o', out], cwd=REPO, env=env, capture_output=True, timeout=900)
    err = (r.stderr or b'').decode('utf-8', 'replace')
    m = None
    for ln in err.splitlines():
        mm = RE_SUM.search(ln)
        if mm:
            m = mm
            break
    bad = []
    if r.returncode != 0:
        bad.append('cc rc=%d' % r.returncode)
    if not m:
        bad.append('缺 -- SSA-Braun 汇总 行')
        funcs = keys = events = vers = phis = deleted = addr = missing = viol = ovf = dfovf = -1
    else:
        funcs, keys, events, vers, phis, deleted, addr, missing, viol, ovf, dfovf = [int(x) for x in m.groups()]
        print('main-source SSA: 函数=%d 键=%d 事件=%d 版=%d φ=%d 删φ=%d 取址=%d 缺定义=%d 违例=%d 溢出=%d DF溢=%d'
              % (funcs, keys, events, vers, phis, deleted, addr, missing, viol, ovf, dfovf))
        if missing != 0:
            bad.append('缺定义=%d（应 0）' % missing)
        if viol != 0:
            bad.append('违例=%d（应 0）' % viol)
        if ovf != 0:
            bad.append('溢出=%d（应 0）' % ovf)
        if dfovf != 0:
            bad.append('DF溢=%d（应 0）' % dfovf)
        if funcs < 1000:
            bad.append('函数=%d（应 >=1000）' % funcs)
        if events <= 50000:
            bad.append('事件=%d（应 >50000）' % events)
    if bad:
        for b in bad:
            print('FAIL:', b)
        print('check_ssa_main_source: FAIL')
        return 1
    print('check_ssa_main_source: PASS（主源 SSA 缺定义=0 · 违例=0 · 溢=0）')
    return 0


if __name__ == '__main__':
    sys.exit(main())
