#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""check_global_ptrarr_deref.py —— 全局指针数组 表达式衰减层级/浮标 判据（R23 GLOBPTRARR）

背景（2026-12-23 虾米 · R23 根治；全量中文锚唯一失败 `feat_zh_ptrarr_deref_cast_ok`）：
  ① 全局指针数组 `static double *qa[2];` 声明登记 未区分「元素是指针」(满转>0) 与「元素是标量」，
     无条件置 `是否浮标=1`（局部/函数内 static 路径早已按 R824 分岔置 `指浮`）⟹ `节点浮性` 的
     「浮点数组名 + 指针算术 解引用」分支把 `*(qa+1)` 误判 double 标量 ⟹ `movsd` 不载指针值；
  ② `表达式指深` 对数组变量 名 ≡ 元素指针层级（漏 +1 衰减层）⟹ `*(qa+1)` 解引用后 层级判 0 ⟹
     `节点指元素` 不命中 ⟹ 双指针减法 `*(qa+1)-*(qa+0)` 不按 8 归一（得 16 应 2）。
  修：全局数组登记 指针元素 → 指浮/指单（镜像 R824）；表达式指深 变量分支 指针数组 名 返 层V+1。
  标量数组 `double fb[4]` / 标量指针 `double *p` 行为逐字不变。

判据（全部通过才 PASS）：
  S1 静态防回退：主源含 R23/R23d/R23g/R23h 标注片段（全局数组 满转 分岔 + 表达式指深 层V + 1 +
     表达式指深 多维部分下标衰减 指D+(维D-深D) + 节点浮性 指针数组根 指浮/指单/基类4 + 节点指元素 R>=2 层级）
  B1 运行态：`double *qa[2]` → `*(qa+1)` 变换 (B=16 / 指针差 T=2 / 地址差 G=16) + 值数组 `double fb[4]` 的 `*(fb+1)=2.5` 对照；legacy/IR 两路运行输出 == 期望
  B2 独立复测：两次运行结果一致
  B4 2D 浮点指针数组 元素解引用/类型化指针差/负例对照（R23j/k/m/q）：
     `static double *d2[2][2]` / `static float *f2[2][2]`：`*d2[0][0]`/`*d2[0][1]`/`*f2[0][0]`/`*f2[0][1]` 浮读；
     `d2[0][1]-d2[0][0]`=1、`(d2[0]+1)-d2[0]`=1（类型化指针差 归一，legacy/IR == gcc）；
     负例对照：`int *g2[2][2]` 解引用 10 / 差 1/1、`char *nm[2][2]` 值 `a b` 正常；
     期望输出 `D 1.5 2.5 F 1.25 2.25 / PD 1 1 / INT 10 1 1 / CH a b`
  B5 外层衰减（R23t）：2D+ 数组 外层 `*(数组+0)` / `(数组+0)[0]` 行地址衰减：
     `static double *d2[2][2]`：`*(d2+0) - d2[0]`=0 字节、`(d2[0]+1)-(d2+0)[0]`=1；
     `static int ia[2][3]`：`(ia+0)[0]-ia[0]`=0、`*(ia+0)[0]`=1、`*(*(ia+0))`=1、`(ia+0)[0][1]`=2、
     `(ia+0)[1][2]`=6、`(ia+1)[0][0]`=4；`***(d2+0)`=1.5、`*(*(d2+0)+1)`=2.5、`*((d2+0)[0][1])`=2.5
     期望 `D 0 1 / IA 0 1 1 2 6 4 / DD 1.5 2.5 2.5`（legacy/IR/gcc 一致）
  B3 深层形态族（R23d/R23g/R23h）：
     `**qa` / `*(qa[0]+1)` / `*(qa+0)[0]` / `**(qa+1)`（双指针数组 多级解引用 浮性 + 下标基 二元 读宽）；
     `static int *g2[2][3]` / `static double *d2[2][2]` 多维指针数组：`g2[0][1]-g2[0][0]`=1、
     `g2[0]+1` 步长=8、`d2[0]+1` 步长=8（部分下标 数组衰减层级 + 指针算术/指针差 归一）
  F1 `check_ir_owns_codegen.py` 16 条全绿 · F2 `check_ir_forms.py` 25/25

用法：python scripts\\check_global_ptrarr_deref.py [--cc qcc_zh_v2.exe]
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
static double fb[4] = {1.5, 2.5, 3.5, 4.5};
static double *qa[2];
int main(void) {
    double *p1;
    double *p0;
    long long G, B, T, TV;
    double v;
    qa[0] = fb; qa[1] = fb + 2;
    p1 = *(qa + 1); p0 = *(qa + 0);
    G = (long long)qa[1] - (long long)qa[0];
    B = (long long)*(qa + 1) - (long long)*(qa + 0);
    T = *(qa + 1) - *(qa + 0);
    TV = p1 - p0;
    v = *(fb + 1);
    printf("%d %d %d %d %.1f\n", (int)G, (int)B, (int)T, (int)TV, v);
    return 0;
}
'''
EXPECT = '16 16 2 2 2.5'

B3 = r'''#include <stdio.h>
static double fb[4] = {1.5, 2.5, 3.5, 4.5};
static double *qa[2];
static int ipool[8] = {10, 20, 30, 40, 50, 60, 70, 80};
static int *g2[2][3];
static double *d2[2][2];
int main(void) {
    double a, b, c, d;
    long long pd, s1, s2;
    qa[0] = fb; qa[1] = fb + 2;
    g2[0][0] = ipool; g2[0][1] = ipool + 1;
    d2[0][0] = fb; d2[0][1] = fb + 1;
    a = **qa;
    b = *(qa[0] + 1);
    c = *(qa + 0)[0];
    d = **(qa + 1);
    pd = g2[0][1] - g2[0][0];
    s1 = (long long)(g2[0] + 1) - (long long)g2[0];
    s2 = (long long)(d2[0] + 1) - (long long)d2[0];
    printf("DEEP %.1f %.1f %.1f %.1f\n", a, b, c, d);
    printf("MD %d %d %d\n", (int)pd, (int)s1, (int)s2);
    return 0;
}
'''
EXPECT_B3 = 'DEEP 1.5 2.5 1.5 3.5\nMD 1 8 8'

B4 = r'''#include <stdio.h>
static double fb[2] = {1.5, 2.5};
static double *d2[2][2];
static float fb2[2] = {1.25f, 2.25f};
static float *f2[2][2];
static int ip[4] = {10, 20, 30, 40};
static int *g2[2][2];
static char *nm[2][2];
int main(void) {
    d2[0][0] = fb; d2[0][1] = fb + 1;
    f2[0][0] = fb2; f2[0][1] = fb2 + 1;
    g2[0][0] = ip; g2[0][1] = ip + 1;
    nm[0][0] = "a"; nm[0][1] = "b";
    printf("D %.1f %.1f F %.2f %.2f\n", *d2[0][0], *d2[0][1], *f2[0][0], *f2[0][1]);
    printf("PD %d %d\n", (int)(d2[0][1] - d2[0][0]), (int)((d2[0] + 1) - d2[0]));
    printf("INT %d %d %d\n", *g2[0][0], (int)(g2[0][1] - g2[0][0]), (int)((g2[0] + 1) - g2[0]));
    printf("CH %s %s\n", nm[0][0], nm[0][1]);
    return 0;
}
'''
EXPECT_B4 = 'D 1.5 2.5 F 1.25 2.25\nPD 1 1\nINT 10 1 1\nCH a b'

B5 = r'''#include <stdio.h>
static double fb[4] = {1.5, 2.5, 3.5, 4.5};
static double *d2[2][2];
static int ia[2][3] = {{1, 2, 3}, {4, 5, 6}};
int main(void) {
    long long r1;
    int y1, y2, y3, y4, y5, y6, y7;
    d2[0][0] = fb; d2[0][1] = fb + 1;
    d2[1][0] = fb + 2; d2[1][1] = fb + 3;
    r1 = (long long)*(d2 + 0) - (long long)d2[0];
    y1 = (int)((d2[0] + 1) - (d2 + 0)[0]);
    y2 = (int)((ia + 0)[0] - ia[0]);
    y3 = *(ia + 0)[0];
    y4 = *(*(ia + 0));
    y5 = (ia + 0)[0][1];
    y6 = (ia + 0)[1][2];
    y7 = (ia + 1)[0][0];
    printf("D %d %d\n", (int)r1, y1);
    printf("IA %d %d %d %d %d %d\n", y2, y3, y4, y5, y6, y7);
    printf("DD %.1f %.1f %.1f\n", ***(d2 + 0), **(*(d2 + 0) + 1), *((d2 + 0)[0][1]));
    return 0;
}
'''
EXPECT_B5 = 'D 0 1\nIA 0 1 1 2 6 4\nDD 1.5 2.5 2.5'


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
    print('  全局指针数组 表达式衰减层级/浮标 判据（R23 GLOBPTRARR）')
    print(f'  编译器: {exe}')
    print('=' * 74)

    src = open(MAIN, encoding='utf-8').read()
    ok_s = ('R23 (2026-12-23): 全局 双/单精度 数组' in src
            and '若 (满转 > 0) { 变量表[变量末序].指浮 = 1' in src
            and '变量数组((字*)(节名表 + 数)) > 0) 返 层V + 1' in src
            and '若 (指D > 0) 返 指D + (维D - 深D)' in src
            and '变量指浮(名浮R) || 变量指单(名浮R) || 变量基登(名浮R) - 1 == 4' in src
            and '若 (表达式指深(数) >= 2) 返 8;' in src
            and '若 (元Sidx <= 0) 元Sidx = 表达式内重(指节)' in src
            and '节型别[子0[数]] == 节点_下标 && 表达式指深(子0[数]) >= 1' in src
            and '表达式基浮(节) == 0 || 表达式指深(节) > 0' in src
            and '浮名(变名) && 表达式指深(数) == 0' in src
            and '变量指深查(变名) == 1 && 表达式指深(数) == 0' in src
            and '表达式指深(子0[节]) > 0) || (子1[节] >= 0 && 表达式指深(子1[节]) > 0)' in src
            and '静 整 行指针根(整 节)' in src
            and '静 整 行宽查(整 根节)' in src
            and '静 空 行薄记(整 根节)' in src
            and '静 整 行指针形(整 节)' in src
            and '行PtrW = 根Hp3; 宽伍 = 行宽查(根Hp3); 行衰W = 1;' in src)
    if not ok_s:
        bad += 1
    print('%-4s %-24s %s' % ('PASS' if ok_s else 'FAIL', 'S1_修标注',
                             '全局数组 指浮分岔 + 表达式指深 指针数组衰减 +1' if ok_s else '未找到 R23 标注片段'))

    tmp = tempfile.mkdtemp(prefix='globptr_', dir=os.environ.get('TEMP'))
    p1 = os.path.join(tmp, 'B1_globptr.c')
    with open(p1, 'w', encoding='utf-8', newline='\n') as f:
        f.write(B1)
    outs = {}
    for mode, env in (('lg', None), ('ir', {_QCGEN: 'ir'})):
        exe_o = os.path.join(tmp, 'b1_%s.exe' % mode)
        rc, out = run_cc(exe, [p1, '-o', exe_o], env)
        if rc != 0:
            bad += 1
            print('FAIL B1 %s 编译失败 rc=%d %s' % (mode, rc, out[:160]))
            break
        runs = []
        for _ in range(2):
            erc, eout = run_cc(exe_o, [])
            runs.append((erc, norm(eout)))
        if runs[0] != runs[1]:
            bad += 1
            print('FAIL B2 %s 两次运行不一致 %r / %r' % (mode, runs[0], runs[1]))
        outs[mode] = runs[0]
    if len(outs) == 2:
        ok = (outs['lg'] == outs['ir'] and outs['lg'][0] == 0 and outs['lg'][1] == EXPECT)
        if not ok:
            bad += 1
        print('%-4s %-24s lg_rc=%d out=%r' % ('PASS' if ok else 'FAIL', 'B1_globptr_runtime',
              outs['lg'][0], outs['lg'][1][:120]))
        if not ok:
            print('     want=%r' % EXPECT)
        if outs['lg'] == outs['ir']:
            print('%-4s %-24s lg==ir（两路一致，两次运行一致）' % ('PASS', 'B2_repeat_stable'))
        else:
            bad += 1
            print('%-4s %-24s lg=%r ir=%r' % ('FAIL', 'B2_repeat_stable', outs['lg'], outs['ir']))

    p3 = os.path.join(tmp, 'B3_deep_ptrarr.c')
    with open(p3, 'w', encoding='utf-8', newline='\n') as f:
        f.write(B3)
    outs3 = {}
    for mode, env in (('lg', None), ('ir', {_QCGEN: 'ir'})):
        exe_o = os.path.join(tmp, 'b3_%s.exe' % mode)
        rc, out = run_cc(exe, [p3, '-o', exe_o], env)
        if rc != 0:
            bad += 1
            print('FAIL B3 %s 编译失败 rc=%d %s' % (mode, rc, out[:160]))
            break
        runs = []
        for _ in range(2):
            erc, eout = run_cc(exe_o, [])
            runs.append((erc, norm(eout)))
        if runs[0] != runs[1]:
            bad += 1
            print('FAIL B3 %s 两次运行不一致 %r / %r' % (mode, runs[0], runs[1]))
        outs3[mode] = runs[0]
    if len(outs3) == 2:
        ok3 = (outs3['lg'] == outs3['ir'] and outs3['lg'][0] == 0 and outs3['lg'][1] == EXPECT_B3)
        if not ok3:
            bad += 1
        print('%-4s %-24s lg_rc=%d out=%r' % ('PASS' if ok3 else 'FAIL', 'B3_deep_ptrarr_runtime',
              outs3['lg'][0], outs3['lg'][1][:160]))
        if not ok3:
            print('     want=%r' % EXPECT_B3)

    p4 = os.path.join(tmp, 'B4_2d_float_ptrarr.c')
    with open(p4, 'w', encoding='utf-8', newline='\n') as f:
        f.write(B4)
    outs4 = {}
    for mode, env in (('lg', None), ('ir', {_QCGEN: 'ir'})):
        exe_o = os.path.join(tmp, 'b4_%s.exe' % mode)
        rc, out = run_cc(exe, [p4, '-o', exe_o], env)
        if rc != 0:
            bad += 1
            print('FAIL B4 %s 编译失败 rc=%d %s' % (mode, rc, out[:160]))
            break
        runs = []
        for _ in range(2):
            erc, eout = run_cc(exe_o, [])
            runs.append((erc, norm(eout)))
        if runs[0] != runs[1]:
            bad += 1
            print('FAIL B4 %s 两次运行不一致 %r / %r' % (mode, runs[0], runs[1]))
        outs4[mode] = runs[0]
    if len(outs4) == 2:
        ok4 = (outs4['lg'] == outs4['ir'] and outs4['lg'][0] == 0 and outs4['lg'][1] == EXPECT_B4)
        if not ok4:
            bad += 1
        print('%-4s %-24s lg_rc=%d out=%r' % ('PASS' if ok4 else 'FAIL', 'B4_2d_float_ptrarr_runtime',
              outs4['lg'][0], outs4['lg'][1][:180]))
        if not ok4:
            print('     want=%r' % EXPECT_B4)

    p5 = os.path.join(tmp, 'B5_outer_row_decay.c')
    with open(p5, 'w', encoding='utf-8', newline='\n') as f:
        f.write(B5)
    outs5 = {}
    for mode, env in (('lg', None), ('ir', {_QCGEN: 'ir'})):
        exe_o = os.path.join(tmp, 'b5_%s.exe' % mode)
        rc, out = run_cc(exe, [p5, '-o', exe_o], env)
        if rc != 0:
            bad += 1
            print('FAIL B5 %s 编译失败 rc=%d %s' % (mode, rc, out[:160]))
            break
        runs = []
        for _ in range(2):
            erc, eout = run_cc(exe_o, [])
            runs.append((erc, norm(eout)))
        if runs[0] != runs[1]:
            bad += 1
            print('FAIL B5 %s 两次运行不一致 %r / %r' % (mode, runs[0], runs[1]))
        outs5[mode] = runs[0]
    if len(outs5) == 2:
        ok5 = (outs5['lg'] == outs5['ir'] and outs5['lg'][0] == 0 and outs5['lg'][1] == EXPECT_B5)
        if not ok5:
            bad += 1
        print('%-4s %-24s lg_rc=%d out=%r' % ('PASS' if ok5 else 'FAIL', 'B5_outer_row_decay_runtime',
              outs5['lg'][0], outs5['lg'][1][:180]))
        if not ok5:
            print('     want=%r' % EXPECT_B5)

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
        print('[通过 PASS] 全局指针数组 表达式衰减/浮标 判据全绿（S1/B1/B2/B3/B4/B5/F1/F2）')
        return 0
    print(f'[FAIL] 失败 {bad} 项')
    return 1


if __name__ == '__main__':
    sys.exit(main())
