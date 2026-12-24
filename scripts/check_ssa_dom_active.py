#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""check_ssa_dom_active —— 路线 v3 Gate 5.1 判据：支配树 从「只在 dump」改成 编译路径常驻激活。

对象: `srclib_jiayan/qcc_zh.jy`（Gate 5.1：构CFG 之后 无条件 反算前驱(0)+构支配()；
      查询口 QCC_DOM=1 或 QCC_DUMP 含 "dom"，不再要求 QCC_DUMP=ir）。

断言（真编译链，驱动 shipped code）:
  1. 默认编译（无 QCC_DOM / 无 QCC_DUMP）rc=0、产物可运行、stderr 无 DOM 查询行（查询门控）；
  2. QCC_DOM=1：stderr 出 `[DOM-ACTIVE]` + `-- DOM 支配树` 头 + idom 表；未定=0；
     idom 表条数 == 块数；可达块数 == 可达值；idom 树性质（深=0⟺idom==自身；否则 idom 可达且 深[idom]==深-1；未达块 深<0）；
     多函数 多根（≥2 个 深=0 的根）；至少一个块 深≥2（树 非平凡）；
     且 产物字节 与 默认编译 逐字节相同（查询 只读）；
  3. QCC_DUMP=dom（不含 "ir"）：同样出 DOM 头/表 且 与 QCC_DOM=1 完全一致；且 stderr **不含** IR 阶段 dump 标记
     （`-- IR CFG 块表` / `L0访数=`）⟹ 支配树 不再依赖 QCC_DUMP=ir。

用法: python -X utf8 scripts/check_ssa_dom_active.py [--cc qcc_zh_seed.exe]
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

PROBE = r'''#include <stdio.h>
static int pick(int x) {
    int r = 1;
    if (x > 0) { r = x * 2; } else { r = -x; }
    int i;
    for (i = 0; i < 3; i++) { r = r + i; }
    if (r > 5) { r = r - 1; } else { r = r + 1; }
    return r;
}
static int other(int y) { int k = 0; if (y) k = y + 1; else k = y - 1; return k; }
int main(void) { printf("%d\n", pick(3) + pick(-2) + other(4)); return 0; }
'''


def run(args, env=None, cwd=None, timeout=180):
    r = subprocess.run(args, cwd=cwd or REPO, env=env, capture_output=True, timeout=timeout)
    return r.returncode, (r.stdout or b'').decode('utf-8', 'replace'), (r.stderr or b'').decode('utf-8', 'replace')


def parse_dom(err):
    m = re.search(r'-- DOM 支配树 \(迭代 idom · 块数=(\d+) · 未定=(\d+)\) --', err)
    m2 = re.search(r'-- DOM 可达性 \(可达=(\d+) · 不可达=(\d+)\) --', err)
    if not m or not m2:
        return None
    n, undef = int(m.group(1)), int(m.group(2))
    reach, unreach = int(m2.group(1)), int(m2.group(2))
    tab = {}
    for mm in re.finditer(r'  DOM 块\[(\d+)\] idom=(-?\d+) 深=(-?\d+) 函号=(-?\d+)', err):
        tab[int(mm.group(1))] = (int(mm.group(2)), int(mm.group(3)), int(mm.group(4)))
    return {'n': n, 'undef': undef, 'reach': reach, 'unreach': unreach, 'tab': tab,
            'active': ('[DOM-ACTIVE]' in err)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(REPO, 'qcc_zh_seed.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(REPO, a.cc)
    if not os.path.exists(cc):
        print('[RED] 缺件: %s' % cc)
        return 1
    w = tmp_dir('qcc_dom_active')
    src = os.path.join(w, 'probe.c')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(PROBE)
    base_env = dict(os.environ)
    for k in ('QCC_DOM', 'QCC_DUMP', 'QCC_RT_PATH', _QCGEN):
        base_env.pop(k, None)
    bad = []

    def sha(p):
        return hashlib.sha256(io.open(p, 'rb').read()).hexdigest()

    # 1) 默认编译（无 dom 查询）
    o1 = os.path.join(w, 'p_default.exe')
    rc, out, err = run([cc, src, '-o', o1], env=base_env)
    if rc != 0 or not os.path.exists(o1):
        print('[RED] 默认编译失败 rc=%d %r' % (rc, err[-200:]))
        return 1
    if '[DOM-ACTIVE]' in err or '-- DOM 支配树' in err:
        bad.append('默认编译（未设 QCC_DOM/QCC_DUMP）不应输出 DOM 查询行')
    rr, rout, _ = run([o1], env=base_env)
    exp_out = (run(['gcc', '-O0', src, '-o', os.path.join(w, 'g.exe')], env=base_env), None)[0]
    if rr != 0:
        bad.append('默认产物运行 rc=%d' % rr)
    # 默认产物 stdout 只要非空/正常；与 gcc 对照（有 gcc 时）
    if exp_out == 0 and os.path.exists(os.path.join(w, 'g.exe')):
        grc, gout, _ = run([os.path.join(w, 'g.exe')], env=base_env)
        if grc != 0 or gout.replace('\r\n', '\n') != rout.replace('\r\n', '\n'):
            bad.append('默认产物输出 != gcc -O0')

    # 2) QCC_DOM=1
    e2 = dict(base_env); e2['QCC_DOM'] = '1'
    o2 = os.path.join(w, 'p_dom.exe')
    rc, out, err = run([cc, src, '-o', o2], env=e2)
    d2 = parse_dom(err)
    if rc != 0 or not os.path.exists(o2):
        bad.append('QCC_DOM=1 编译失败 rc=%d' % rc)
    if not d2 or not d2['active']:
        bad.append('QCC_DOM=1 未输出 [DOM-ACTIVE]/DOM 头')
    else:
        n = d2['n']; tab = d2['tab']
        if n <= 0:
            bad.append('块数=%d' % n)
        if d2['undef'] != 0:
            bad.append('未定 idom=%d != 0' % d2['undef'])
        if len(tab) != n:
            bad.append('idom 表条数 %d != 块数 %d' % (len(tab), n))
        if d2['reach'] <= 0 or d2['reach'] != d2['unreach']:
            pass
        roots = 0; deep = 0; viol = 0; rcnt = 0
        for b, (p, d, f) in tab.items():
            if d < 0:
                if p != -1:
                    viol += 1
                continue
            rcnt += 1
            if p == b:
                if d != 0:
                    viol += 1
                roots += 1
            else:
                if p not in tab or tab[p][1] != d - 1 or tab[p][1] < 0:
                    viol += 1
                if d >= 2:
                    deep += 1
                # 沿 idom 链必须到根且深度递减
                x = b; step = 0
                while x in tab and tab[x][0] != x and step <= n:
                    nx = tab[x][0]
                    if nx not in tab or tab[nx][1] != tab[x][1] - 1:
                        viol += 1
                        break
                    x = nx; step += 1
                if step > n:
                    viol += 1
        if viol:
            bad.append('idom 树性质 违例=%d' % viol)
        if rcnt != d2['reach']:
            bad.append('深>=0 块数 %d != 可达 %d' % (rcnt, d2['reach']))
        if d2['n'] - rcnt != d2['unreach']:
            bad.append('深<0 块数 %d != 不可达 %d' % (d2['n'] - rcnt, d2['unreach']))
        if roots < 2:
            bad.append('多函数 树根数=%d < 2（期望 ≥2 根）' % roots)
        if deep < 1:
            bad.append('无 深>=2 的块（支配树 平凡）')
        if sha(o2) != sha(o1):
            bad.append('QCC_DOM=1 产物字节 != 默认产物（查询应只读）')
        print('QCC_DOM=1: 块=%d 未定=%d 可达=%d 不可达=%d 根=%d 深>=2=%d' % (n, d2['undef'], d2['reach'], d2['unreach'], roots, deep))

    # 3) QCC_DUMP=dom（不含 ir）
    e3 = dict(base_env); e3['QCC_DUMP'] = 'dom'
    o3 = os.path.join(w, 'p_dumpdom.exe')
    rc, out, err3 = run([cc, src, '-o', o3], env=e3)
    d3 = parse_dom(err3)
    if rc != 0:
        bad.append('QCC_DUMP=dom 编译失败 rc=%d' % rc)
    if not d3:
        bad.append('QCC_DUMP=dom 未输出 DOM 头')
    else:
        if '-- IR CFG 块表' in err3 or 'L0访数=' in err3 or '-- IR SSA' in err3:
            bad.append('QCC_DUMP=dom 仍触发了 IR 阶段 dump ⟹ 仍依赖 QCC_DUMP=ir?')
        if d2 and (d3['n'], d3['undef'], d3['reach'], d3['tab']) != (d2['n'], d2['undef'], d2['reach'], d2['tab']):
            bad.append('QCC_DUMP=dom 的 支配树 != QCC_DOM=1 的（两查询口不一致）')
        if sha(o3) != sha(o1):
            bad.append('QCC_DUMP=dom 产物字节 != 默认产物')
        print('QCC_DUMP=dom: 块=%d 未定=%d 可达=%d (与 QCC_DOM=1 一致=%s)' % (
            d3['n'], d3['undef'], d3['reach'], bool(d2 and d3['tab'] == d2['tab'])))

    if bad:
        print('[RED] Gate 5.1 支配树激活 判据:')
        for b in bad:
            print('  - ' + b)
        return 1
    print('== Gate 5.1 支配树激活 判据: PASS（编译路径常驻 + QCC_DOM=1 / QCC_DUMP=dom 可查 + idom 树性质 0 违例 + 只读）==')
    return 0


if __name__ == '__main__':
    sys.exit(main())
