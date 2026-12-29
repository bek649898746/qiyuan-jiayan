#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""check_float_array_deref.py —— 浮点数组名+整数 解引用 判据（R17 FLOATARRDEREF）

背景（2026-12-23 虾米 · R17 根治；R16 另案）：
  `static double gd[4]; *(gd + 1)`（全局/局部/float/成员数组名 + 指针算术）被 `节点浮性` 判非浮
  ⟹ 解引用按整数读 8 字节（double 位模式）⟹ `(int)*(gd+1)` 得 0、`1u+(unsigned)*(gd+1)` 得 1、
  `double x = *(gd+1)` 得 4.6e18（gcc：20 / 21 / 20.5）。经 `double *p = gd; *(p+1)` 正确
  （链根变量 基类码==4 分支命中）。
  修（共享语义路径；主源仅 +1 行）：
    `节点浮性` 链根分支补「浮点数组名 + 指针算术 解引用」判据：
    指节 是 二元 ± 且 左子=链根变量 且 变量数组!=0 && 变量是否浮 ⟹ 返 1
    （限定 二元± 左子=根，不得误伤 `*(uint*)&arr[0]` 之类的取址/转型基；
     不动 `表达式基浮` —— 它被 下标/赋值/float 单精度 消费，全局加「数组浮」会误伤 float 数组）。
判据（全部通过才 PASS）：
  S1 静态防回退：主源含 R17 标注 + 浮点数组名判据 + 子0[指节] == 根五
  B1 浮点数组解引用多形态（全局/局部 double、float、形参、返回、强转、常数加）
     legacy 与 IR 两路 运行输出 == gcc -O0 期望值
  F1 `check_ir_owns_codegen.py` 16 条全绿 · F2 `check_ir_forms.py` 25/25

用法：python scripts\\check_float_array_deref.py [--cc qcc_zh_v2.exe]
退出码：0 = PASS；1 = FAIL；2 = 环境未就绪
"""
from qcc_codegen import ENV_VAR as _QCGEN
import argparse
import os
import subprocess
import sys
import tempfile

sys.stdout.reconfigure(encoding='utf-8', errors='replace')

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAIN = os.path.join(ROOT, 'srclib_jiayan', 'qcc_zh.jy')

B1 = r'''#include <stdio.h>
static double gd[4] = {10.5, 20.5, 30.5, 40.5};
static float gf[4] = {10.5f, 20.5f, 30.5f, 40.5f};
static double d1(void) { return *(gd + 1); }
static int d2(void) { return (int)*(gd + 1); }
static unsigned d3(void) { return 1u + (unsigned)*(gd + 1); }
static double d4(double *p) { return *(p + 1); }
static double d5(double arr[]) { return *(arr + 1); }
static double d6(void) { return 1.0 + *(gd + 1); }
static double d8(void) { float *f = gf; return *(f + 1); }
int main(void) {
    double da[4] = {10.5, 20.5, 30.5, 40.5};
    printf("%.1f %d %u %.1f %.1f %.1f %.1f\n", d1(), d2(), d3(), d4(da), d5(da), d6(), d8());
    double y = *(da + 1);
    printf("y=%.1f x=%.1f z=%.1f\n", y, *(gd + 1), *(gf + 1));
    return 0;
}
'''

EXPECT = '20.5 20 21 20.5 20.5 21.5 20.5\ny=20.5 x=20.5 z=20.5'


def run_cc(exe, args, env_extra=None):
    env = dict(os.environ)
    env[_QCGEN] = 'legacy'
    if env_extra:
        env.update(env_extra)
    rt = os.path.join(ROOT, 'srclib', 'qcc_rt.c')
    if os.path.exists(rt):
        env['QCC_RT_PATH'] = rt
    p = subprocess.run([exe] + args, capture_output=True, text=True,
                       encoding='utf-8', errors='replace', env=env)
    return p.returncode, (p.stdout or '') + (p.stderr or '')


def norm(txt):
    return '\n'.join(l.rstrip() for l in txt.replace('\r\n', '\n').strip().splitlines())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(ROOT, 'qcc_zh_v2.exe'))
    a = ap.parse_args()
    exe = a.cc if os.path.isabs(a.cc) else os.path.join(ROOT, a.cc)
    if not os.path.exists(exe):
        print(f'[环境] 找不到编译器: {exe}')
        return 2
    if not os.path.exists(MAIN):
        print(f'[环境] 找不到主源: {MAIN}')
        return 2

    bad = 0
    print('=' * 74)
    print('  浮点数组名+整数 解引用 判据（R17 FLOATARRDEREF）')
    print(f'  编译器: {exe}')
    print('=' * 74)

    src = open(MAIN, encoding='utf-8').read()
    ok_s = ('R17: 浮点数组名 + 指针算术 解引用' in src
            and '变量数组((字*)(节名表 + 根五)) != 0 && 变量是否浮' in src
            and '子0[指节] == 根五' in src)
    if not ok_s:
        bad += 1
    print('%-4s %-24s %s' % ('PASS' if ok_s else 'FAIL', 'S1_修标注',
                             '节点浮性 浮点数组名 + 二元± 左子=根（指针算术 解引用）' if ok_s
                             else '未找到 R17 标注片段'))

    tmp = tempfile.mkdtemp(prefix='farrderef_', dir=os.environ.get('TEMP'))
    p = os.path.join(tmp, 'B1_float_arr.c')
    with open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(B1)
    outs = {}
    for mode, env in (('lg', None), ('ir', {_QCGEN: 'ir'})):
        exe_o = os.path.join(tmp, 'b1_%s.exe' % mode)
        rc, out = run_cc(exe, [p, '-o', exe_o], env)
        if rc != 0:
            bad += 1
            print('FAIL B1 %s 编译失败 rc=%d %s' % (mode, rc, out[:120]))
            break
        erc, eout = run_cc(exe_o, [])
        outs[mode] = (erc, norm(eout))
    if len(outs) == 2:
        ok = (outs['lg'] == outs['ir'] and outs['lg'][0] == 0 and outs['lg'][1] == EXPECT)
        if not ok:
            bad += 1
        print('%-4s %-24s lg_rc=%d out=%r' % ('PASS' if ok else 'FAIL', 'B1_float_arr_deref',
              outs['lg'][0], outs['lg'][1][:90]))
        if not ok:
            print('     want=%r' % EXPECT)

    for tag, sname, needle in (('F1_owns', 'check_ir_owns_codegen.py', 'IR 十六条判据全绿'),
                               ('F2_forms', 'check_ir_forms.py', '形态族：25/25 通过')):
        cp = os.path.join(ROOT, 'scripts', sname)
        r = subprocess.run([sys.executable, '-X', 'utf8', cp, '--cc', exe],
                           capture_output=True, text=True, encoding='utf-8', errors='replace')
        out = (r.stdout or '') + (r.stderr or '')
        ok = (r.returncode == 0 and needle in out)
        if not ok:
            bad += 1
        print('%-4s %-24s %s' % ('PASS' if ok else 'FAIL', tag,
                                 needle if ok else ('%s rc=%d' % (sname, r.returncode))))

    print()
    if bad == 0:
        print('[通过 PASS] 浮点数组名+整数 解引用判据全绿（S1/B1/R/F1/F2）')
        return 0
    print(f'[FAIL] 失败 {bad} 项')
    return 1


if __name__ == '__main__':
    sys.exit(main())
