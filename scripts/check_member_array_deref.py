#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""check_member_array_deref.py —— 结构体成员数组字段+指针算术 解引用 判据（R18 MEMARRDEREF）

背景（2026-12-23 虾米 · R18 根治；R17 另案）：
  `struct S { double d[4]; }; static struct S gs; *(gs.d + 1)` —— 成员数组字段 + 指针算术 解引用
  被 `节点浮性` 判非浮 ⟹ 解引用按整数读 8 字节（double 位模式）；且 `例 节点_成员` 的值读分支
  对数组字段（`末凶一` 真）仍按 `终捌` 发浮点标量读（双发射：读数组首元素进 xmm0，覆盖/错值）。
  经 `double *p = gs.d; *(p+1)` / `gs.d[1]` 正确（链根/下标路径已判浮）。
修（共享语义路径；主源多点）：
  1) `节点浮性` 链根分支补「成员数组字段 + 指针算术 解引用」判据：指节 是 二元 ± 且 左子=成员/箭头，
     宿主构序 的该字段 末凶一 && 终捌 ⟹ 返 1（不误伤 `*(uint*)&obj.member` 转型/取址基）；
  2) `表达式基浮` 加同源窄分支（二元 ± 左子=成员/箭头浮数组字段）⟹ 解引用节点的
     ① 缓存守卫（表达式基浮）不再把真浮解引用排除（镜像 R17 浮点数组名走 经标Z 的口径）；
  3) `例 节点_成员` 的静态/局部结构体成员、箭头 64 位分支、数组[i].字段 浮读分支
     一律加 `!末凶一(...)` 守卫（数组字段的值 = 地址，不得按浮点标量载；C11 6.3.2.1 衰减）；
  4) IR 侧 局部结构体 成员登记（态3）同源加 `!末凶一` 守卫。
判据（全部通过才 PASS）：
  S1 静态防回退：主源含 R18 标注片段 + 两处判据 + 成员分支守卫
  B1 成员数组解引用多形态（全局/局部/指针/数组元素/float/int/返回/加/cast/赋值）
     legacy 与 IR 两路 运行输出 == gcc -O0 期望值
  F1 `check_ir_owns_codegen.py` 16 条全绿 · F2 `check_ir_forms.py` 25/25

用法：python scripts\\check_member_array_deref.py [--cc qcc_zh_v2.exe]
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
struct S { double d[4]; float f[4]; int n[4]; };
static struct S gs = {{10.5, 20.5, 30.5, 40.5}, {1.5f, 2.5f, 3.5f, 4.5f}, {7, 8, 9, 10}};
static double g1(void) { return *(gs.d + 1); }
static float g2(void) { return *(gs.f + 2); }
static int g3(void) { return *(gs.n + 3); }
static double g4(struct S *p) { return *(p->d + 1); }
static float g5(struct S *p) { return *(p->f + 2); }
static double g6(void) { struct S ls; int i; for (i = 0; i < 4; i++) { ls.d[i] = 100.5 + i; ls.f[i] = 10.5f + i; ls.n[i] = 20 + i; } return *(ls.d + 2); }
static double g7(void) { struct S a[2]; a[1].d[0] = 5.5; a[1].d[1] = 6.5; a[1].d[2] = 7.5; a[1].d[3] = 8.5; return *(a[1].d + 2); }
static double g8(struct S *p) { return *(p->d + 1) + 1.0; }
static int g9(struct S *p) { return (int)*(p->d + 2); }
static double g10(struct S *p) { double x = *(p->d + 3); return x; }
int main(void) {
    struct S ls;
    ls.d[0] = 1.5; ls.d[1] = 2.5; ls.d[2] = 3.5; ls.d[3] = 4.5;
    ls.f[0] = 1.5f; ls.f[1] = 2.5f; ls.f[2] = 3.5f; ls.f[3] = 4.5f;
    ls.n[0] = 1; ls.n[1] = 2; ls.n[2] = 3; ls.n[3] = 4;
    printf("%.1f %.1f %d %.1f %.1f %.1f %.1f %.1f %d %.1f\n", g1(), (double)g2(), g3(), g4(&gs), (double)g5(&gs), g6(), g7(), g8(&gs), g9(&gs), g10(&gs));
    printf("loc %.1f %d %.1f\n", *(ls.d + 1), *(ls.n + 2), *(gs.d + 2) + 0.25);
    return 0;
}
'''

EXPECT = '20.5 3.5 10 20.5 3.5 102.5 7.5 21.5 30 40.5\nloc 2.5 3 30.8'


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
    print('  结构体成员数组字段+指针算术 解引用 判据（R18 MEMARRDEREF）')
    print(f'  编译器: {exe}')
    print('=' * 74)

    src = open(MAIN, encoding='utf-8').read()
    ok_s = ('R18: 结构体 成员数组字段 + 指针算术 解引用' in src
            and '构M18' in src
            and 'R18: 表达式基浮' in src
            and '终捌(串值, 函) && !末凶一(串值, 函)' in src
            and '终捌(串值, 函) && 度九 != -2 && !末凶一(串值, 函)' in src)
    if not ok_s:
        bad += 1
    print('%-4s %-24s %s' % ('PASS' if ok_s else 'FAIL', 'S1_修标注',
                             '节点浮性 成员数组字段 + 表达式基浮 二元窄分支 + 成员值读 末凶一 守卫' if ok_s
                             else '未找到 R18 标注片段'))

    tmp = tempfile.mkdtemp(prefix='memarrderef_', dir=os.environ.get('TEMP'))
    p = os.path.join(tmp, 'B1_member_arr.c')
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
        print('%-4s %-24s lg_rc=%d out=%r' % ('PASS' if ok else 'FAIL', 'B1_member_arr_deref',
              outs['lg'][0], outs['lg'][1][:110]))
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
        print('[通过 PASS] 结构体成员数组字段解引用判据全绿（S1/B1/F1/F2）')
        return 0
    print(f'[FAIL] 失败 {bad} 项')
    return 1


if __name__ == '__main__':
    sys.exit(main())
