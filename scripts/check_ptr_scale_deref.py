#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""check_ptr_scale_deref.py —— 指针算术缩放误判（解引用-二元 / typedef 指针形参）判据（R16）

背景（2026-12-23 虾米 · R16 根治；_施工单_四条错码与修法口径_启元_20261125 §一 A4
「`1u + (unsigned)(*(ip+1))` 应 21 得 24」+ _施工单_待裁定11处处置 B 类 #1）：

  A. `节点指元素` 的解引用-二元 分支（C9b 衰减）：原对**任何** `*(x + n)` 都返 `表达式内重`
     （= pointee 宽）⟹ 外层二元（`1u + *(p+1)` / `*(p+1) + 1u`）把右侧标量当**指针**、
     把另一侧整数按 pointee 宽缩放（unsigned char* 得 28 / int* 24 / short* 22 / ull* 28；
     gcc 恒 21）。修：该分支只对「解引用结果仍是指针/数组」生效：
       `表达式指深(数) > 0`（多级指针）或 链根变量是 指针到数组（`变量指到数组`，C9b 原用途）。
  B. typedef 指针别名形参：`typedef unsigned char B; typedef B *BP1; f(BP1 b)` 的 b 形参
     `指内` 登记成 8（应 1）—— 因为 (1) typedef 类型名扫描把指针别名自身的尺寸 8 当 8 字节
     整数（置 `容丁`），(2) 形参 `指内` 赋值未用 `型定指元P`（指向元素尺寸）。修：标量标志
     对 `是否指针标` 的 typedef 不置；形参 指内 优先 `型定指元P`。

判据（全部通过才 PASS）：
  S1 静态防回退：主源含 R16 标注 + 解指R 门槛 + 型定指元P 优先 + 指针别名不置标量标志
  B1 typedef 指针形参 `1u + (unsigned)(*(b+1))`（原案例）
  B2 拆形态（r0..r7：cast/无cast/下标/变量暂存/2u+）
  B3 pointee 类型族（uc/c/sc/short/ushort/long/ull/void**/BP1）
  B4 回归载体（C9b 指针到数组 `*((*(pm+1))+2)` + 全局/局部数组/多级指针地址差）
  R  每个载体 legacy 与 IR 两路 运行输出 == 期望（gcc -O0 实测值），且两路逐字相同
  F1 `check_ir_owns_codegen.py` 16 条全绿 · F2 `check_ir_forms.py` 25/25

用法：python scripts\\check_ptr_scale_deref.py [--cc qcc_zh_v2.exe]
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
typedef unsigned char B;
typedef B *BP1;
static unsigned r0(BP1 b) { return 1u + (unsigned)(*(b + 1)); }
int main(void) {
    B a[4] = { 10, 20, 30, 40 };
    printf("%u\n", r0(a));
    return 0;
}
'''

B2 = r'''#include <stdio.h>
typedef unsigned char B;
typedef B *BP1;
static unsigned r0(BP1 b) { return 1u + (unsigned)(*(b + 1)); }
static unsigned r1(BP1 b) { return (unsigned)(*(b + 1)); }
static unsigned r2(BP1 b) { return 1u + *(b + 1); }
static unsigned r3(BP1 b) { return 1u + (unsigned)b[1]; }
static unsigned r4(BP1 b) { return *(b + 1); }
static unsigned r5(BP1 b) { return 1u + (unsigned)(b[1]); }
static unsigned r6(BP1 b) { unsigned t = *(b + 1); return 1u + (unsigned)t; }
static unsigned r7(BP1 b) { return 2u + (unsigned)(*(b + 1)); }
int main(void) {
    B a[4] = { 10, 20, 30, 40 };
    printf("%u %u %u %u %u %u %u %u\n", r0(a), r1(a), r2(a), r3(a), r4(a), r5(a), r6(a), r7(a));
    return 0;
}
'''

B3 = r'''#include <stdio.h>
static unsigned f_uc(unsigned char *p) { return 1u + (unsigned)*(p + 1); }
static unsigned f_c(char *p) { return 1u + (unsigned)*(p + 1); }
static unsigned f_sc(signed char *p) { return 1u + (unsigned)*(p + 1); }
static unsigned f_sh(short *p) { return 1u + (unsigned)*(p + 1); }
static unsigned f_ush(unsigned short *p) { return 1u + (unsigned)*(p + 1); }
static unsigned f_l(long *p) { return 1u + (unsigned)*(p + 1); }
static unsigned f_ull(unsigned long long *p) { return 1u + (unsigned)*(p + 1); }
static unsigned f_vp(void **p) { return 1u + (unsigned)(long)*(p + 1); }
typedef unsigned char B; typedef B *BP1;
static unsigned f_bp1(BP1 p) { return 1u + (unsigned)*(p + 1); }
int main(void) {
    unsigned char uc[4] = {10,20,30,40};
    char c[4] = {10,20,30,40};
    signed char sc[4] = {10,20,30,40};
    short sh[4] = {10,20,30,40};
    unsigned short ush[4] = {10,20,30,40};
    long l[4] = {10,20,30,40};
    unsigned long long ull[4] = {10,20,30,40};
    void *vp[4] = {0, (void*)20, 0, 0};
    printf("%u %u %u %u %u %u %u %u\n", f_uc(uc), f_c(c), f_sc(sc), f_sh(sh), f_ush(ush), f_l(l), f_ull(ull), f_vp(vp));
    printf("bp1=%u\n", f_bp1(uc));
    return 0;
}
'''

B4 = r'''#include <stdio.h>
typedef unsigned char B;
typedef B *BP1;
static int ga[4] = {1, 2, 3, 4};
static double gd[4] = {10.0, 20.0, 30.0, 40.0};
static unsigned f1(BP1 b) { return 1u + (unsigned)*(b + 1); }
static unsigned f2(int *p) { return 1u + (unsigned)*(p + 1); }
static unsigned f3(double *p) { return 1u + (unsigned)*(p + 1); }
static unsigned f4(BP1 b) { BP1 q = b; return 1u + (unsigned)*(q + 1); }
static unsigned f5(void) { return 1u + (unsigned)*(ga + 1); }
static int f6(void) {
    int a[2][3] = {{1, 2, 3}, {4, 5, 6}};
    int (*pm)[3] = a;
    int v1 = *((*(pm + 1)) + 2);
    int v2 = (*(pm + 1))[1];
    int v3 = pm[1][2];
    return v1 * 100 + v2 * 10 + v3;
}
int main(void) {
    B b[4] = {10, 20, 30, 40};
    int ia[4] = {10, 20, 30, 40};
    double da[4] = {10.0, 20.0, 30.0, 40.0};
    int a2[2][3] = {{1, 2, 3}, {4, 5, 6}};
    int (*pm)[3] = a2;
    char cs[4] = {7, 8, 9, 10};
    printf("%u %u %u %u %u\n", f1(b), f2(ia), f3(da), f4(b), f5());
    printf("%d %d %d %d\n", f6(), 1 + *(ia + 1), pm[1][2], (int)(*(cs + 2)));
    printf("%ld %ld %ld\n", (long)((char*)(ia + 1) - (char*)ia), (long)((char*)(gd + 1) - (char*)gd), (long)((char*)(pm + 1) - (char*)pm));
    return 0;
}
'''

CASES = [
    ('B1_bp1_orig', B1, '21'),
    ('B2_shapes', B2, '21 20 21 21 20 21 21 22'),
    ('B3_pointee_types', B3, '21 21 21 21 21 21 21 21\nbp1=21'),
    ('B4_reg_c9b', B4, '21 21 21 21 3\n656 21 6 9\n4 8 12'),
]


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
    print('  指针算术缩放误判判据（R16：解引用-二元衰减 + typedef 指针形参 指内）')
    print(f'  编译器: {exe}')
    print('=' * 74)

    src = open(MAIN, encoding='utf-8').read()
    ok_s = ('R16 (2026-12-23 虾米 · 根治 §十八 A4)' in src
            and '变量指到数组((字*)(节名表 + 根R))' in src
            and '(型定指元P > 0) ? 型定指元P' in src
            and src.count('!型定表[型定序二].是否指针标') >= 5)
    if not ok_s:
        bad += 1
    print('%-4s %-24s %s' % ('PASS' if ok_s else 'FAIL', 'S1_三修标注',
                             '解指R 门槛 + 型定指元P 优先 + 指针别名不置标量标志（>=5 处）' if ok_s
                             else '未找到 R16 标注/修法片段'))

    tmp = tempfile.mkdtemp(prefix='ptrscale_', dir=os.environ.get('TEMP'))
    for name, body, want in CASES:
        p = os.path.join(tmp, name + '.c')
        with open(p, 'w', encoding='utf-8', newline='\n') as f:
            f.write(body)
        outs = {}
        for mode, env in (('lg', None), ('ir', {_QCGEN: 'ir'})):
            exe_o = os.path.join(tmp, '%s_%s.exe' % (name, mode))
            rc, out = run_cc(exe, [p, '-o', exe_o], env)
            if rc != 0:
                bad += 1
                print('FAIL %-24s %s 编译失败 rc=%d %s' % (name, mode, rc, out[:120]))
                break
            erc, eout = run_cc(exe_o, [])
            outs[mode] = (erc, norm(eout))
        if len(outs) != 2:
            continue
        ok_out = (outs['lg'] == outs['ir'] and outs['lg'][0] == 0 and outs['lg'][1] == want)
        if not ok_out:
            bad += 1
        print('%-4s %-24s lg_rc=%d out=%r want=%r' % ('PASS' if ok_out else 'FAIL', name,
              outs['lg'][0], outs['lg'][1][:60], want[:60]))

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
        print('[通过 PASS] 指针算术缩放误判判据全绿（S1/B1..B4/R/F1/F2）')
        return 0
    print(f'[FAIL] 失败 {bad} 项')
    return 1


if __name__ == '__main__':
    sys.exit(main())
