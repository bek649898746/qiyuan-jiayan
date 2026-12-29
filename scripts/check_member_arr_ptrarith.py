#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""check_member_arr_ptrarith.py —— 结构体成员数组字段 指针算术/指针差 判据（R19 MEMARRPTR）

背景（2026-12-23 虾米 · R19 根治；R18 另案）：
  `struct S { double d[4]; float f[4]; int n[4]; }; static struct S gs;`
  `(char*)(gs.d + 1) - (char*)gs.d` 得 1（gcc 8）· `gs.f + 1` 得 1（gcc 4）· `q->d + 2` 得 2（gcc 16）·
  `double *p = gs.d + 1; *p` 得 11.5（浮点加法 10.5+1，应 地址+8 → 20.5）。
  根因：`终捌`（字段值是否双精度）对 **浮点数组字段**（`double d[4]`/`float f[4]`：副优=1、原进=0）也返真 ⟹
    1) 解析期 `后缀链` 给成员节点打 `节浮标=1`（`央终浮`/`央终浮八` 无 `末凶一` 守卫）⟹ 加法() 把 `gs.d + 1`
       标浮 ⟹ 二元走 **浮点加法**（10.5+1=11.5）而非 指针算术（gs.d+8），指针差 变 11.5-10.5=1；
    2) `节点浮性` 成员分支 / ① 缓存 也判 浮（值=地址 按 C11 6.3.2.1 不是 浮点标量）。
修（共享语义路径；`srclib_jiayan/qcc_zh.jy`）：
  1) 解析期 `后缀链` 两处 成员 浮标判据（`央终浮`/`央终浮八`）加 `!末凶一(间四, 央)`；
  2) `节点浮性` 成员/箭头 分支：数组字段 整支 不判浮（`终捌` 与 子0 递归 均 不 继承）；
  3) `节点浮性` ① 缓存 守卫 也 排除 成员/箭头 数组字段（即使 某处 浮标=1）；
  4) 解析期 后缀链 下标：底 是 成员/箭头 浮点数组字段 ⟹ 下标节点 继承 节浮标=1（IR 态13 浮读依赖；成员自身不标 —— 修 R19d 引发 D3 锚 `feat_zh_member_float_arr_ok` legacy/IR DIFF）。
判据（全部通过才 PASS）：
  S1 静态防回退：主源含 R19 标注片段（解析期两处 + 节点浮性 ①/成员分支）
  B1 成员数组字段 指针算术/指针差 多形态（char* 转型差、double*/float*/int*、&d[0]、->、+=、
     `double *p = gs.d + k`、`gs.d + 1` 再次加）
     legacy 与 IR 两路 运行输出 == gcc -O0 期望值
  F1 `check_ir_owns_codegen.py` 16 条全绿 · F2 `check_ir_forms.py` 25/25

用法：python scripts\\check_member_arr_ptrarith.py [--cc qcc_zh_v2.exe]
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
static double gd[4] = {10.5, 20.5, 30.5, 40.5};
static long f1(void) { return (long)((char*)(gs.d + 1) - (char*)gs.d); }
static long f2(void) { double *p = gs.d; return (long)((char*)(p + 1) - (char*)p); }
static long f3(void) { return (long)((char*)(gd + 1) - (char*)gd); }
static long f4(void) { double *p = gd; return (long)((char*)(p + 1) - (char*)p); }
static long f5(void) { return (long)((char*)(gs.f + 1) - (char*)gs.f); }
static long f6(void) { return (long)((char*)(gs.n + 1) - (char*)gs.n); }
static long f7(void) { return (long)((char*)(gs.d + 1) - (char*)&gs.d[0]); }
static long f8(struct S *q) { return (long)((char*)(q->d + 2) - (char*)q->d); }
static double p1(void) { double *p = gs.d + 1; return *p; }
static float p2(void) { float *p = gs.f + 2; return *p; }
static double p3(void) { double *p = gs.d; p = p + 2; return *p; }
static double p4(struct S *q) { double *p = q->d + 3; return *p; }
static double p5(void) { double *p = gs.d + 1; return *(p + 1); }
int main(void) {
    printf("%ld %ld %ld %ld %ld %ld %ld %ld\n", f1(), f2(), f3(), f4(), f5(), f6(), f7(), f8(&gs));
    printf("d2=%ld i=%ld\n", (long)((gs.d + 2) - gs.d), (long)((gs.n + 3) - gs.n));
    printf("%.1f %.1f %.1f %.1f %.1f\n", p1(), (double)p2(), p3(), p4(&gs), p5());
    double *q = gs.d + 1;
    printf("q=%.1f r=%.1f\n", *q, *(gs.f + 1) * 2.0);
    return 0;
}
'''

EXPECT = '8 8 8 8 4 4 8 16\nd2=2 i=3\n20.5 3.5 30.5 40.5 30.5\nq=20.5 r=5.0'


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
    print('  结构体成员数组字段 指针算术/指针差 判据（R19 MEMARRPTR）')
    print(f'  编译器: {exe}')
    print('=' * 74)

    src = open(MAIN, encoding='utf-8').read()
    ok_s = ('R19: 数组字段 值=地址 (C11 6.3.2.1) 不是 浮点标量' in src
            and 'R19: 成员/箭头 数组字段 即使 浮标被' in src
            and 'R19: 数组字段 值=地址 (C11 6.3.2.1) —— 原 终捌' in src
            and 'R19: 嵌套链 同上' in src
            and 'R19: 浮点 数组字段 的 下标元素 是 浮点标量' in src
            and src.count('!末凶一(间四, (字*)(节名表 + 央))') >= 2)
    if not ok_s:
        bad += 1
    print('%-4s %-24s %s' % ('PASS' if ok_s else 'FAIL', 'S1_修标注',
                             '解析期 后缀链 成员 浮标 !末凶一 + 节点浮性 ①/成员分支 数组字段不判浮' if ok_s
                             else '未找到 R19 标注片段'))

    tmp = tempfile.mkdtemp(prefix='memarrptr_', dir=os.environ.get('TEMP'))
    p = os.path.join(tmp, 'B1_member_arr_ptr.c')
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
        print('%-4s %-24s lg_rc=%d out=%r' % ('PASS' if ok else 'FAIL', 'B1_member_arr_ptrarith',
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
        print('[通过 PASS] 结构体成员数组字段 指针算术/指针差 判据全绿（S1/B1/F1/F2）')
        return 0
    print(f'[FAIL] 失败 {bad} 项')
    return 1


if __name__ == '__main__':
    sys.exit(main())
