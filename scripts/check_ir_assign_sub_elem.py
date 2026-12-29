# -*- coding: utf-8 -*-
"""判据：刀2272 —— 态1 下标基的箭头载值 + 赋值表达式作下标基的元素宽。

用法: python scripts/check_ir_assign_sub_elem.py [--cc qcc_zh_v2.exe]

病灶（两处，同一文件 git kwset.c 的两个首差）：
  ① `links[depth]->rlink = link`（`kwsincr`，首差 0xdf59）：
     基 `links[depth]` 登记为 态1（局部 1D 数组元素，`解引=0`，因 legacy 当时处于地址口径）；
     态22 真发射点原先只重放基、按 解引=0 只给元素地址 ⟹ 直接 `mov [rax],rbx`
     把指针写进 links 槽（真错码），少一条 `mov rax,[rax]`。
     修：态22 的 态1 下标基 + 箭头成员，按 态13 专支同一判据补 `缓劣`。
  ② `(end += d)[-1]`（`cwexec`，首差 0x120a5）：
     基是**赋值表达式**，元素宽原落兜底 4（legacy `shl r11d,2`，以 char* 的 -1 下标
     按 ×4 取址，读到错误字节——真错码）；IR 按 1。
     修：下标通用基的 `满寅` 在**该消费点**解析到赋值表达式的 LHS（C 语义：赋值表达式的
     值类型 = LHS 类型），即 `表达式内重(子0[赋值])`。
     ⚠️ 不在 `表达式内重` 加全局赋值支：那会让 `表达式内重(双精度赋值)==8` 命中
     「8 字节整数提升」判据（浮性谓词不建模赋值表达式），实测 vf_scale / vf_overlay /
     vf_colormap / vf_zoompan 四文件 `cvtsi2sd rax/eax` 倒退（见
     `_evidence/20261213_knife2272/NEGATIVE_RESULT_A.md`）。

通过条件：
  ① git kwset.c 两模式整 .o 字节相同；
  ② `_t/asgnsub.c`（`(p += d)[-1]`，char*）两模式字节相同，且 IR/legacy 运行输出 == gcc 期望；
  ③ 上述四个 ffmpeg 文件两模式整 .o 字节相同（负结果 A 的回归守卫）。
"""
from qcc_codegen import ENV_VAR as _QCGEN
import argparse
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GIT = r'C:\Users\Administrator\Desktop\git-2.45.2'
KW = os.path.join(GIT, 'kwset.c')
AS = os.path.join(ROOT, '_t', 'asgnsub.c')
GFLAGS = ['-I', os.path.join(ROOT, 'compat_prelude.h'),
          '-I', os.path.join(GIT, 'compat', 'regex'),
          '-I', GIT,
          '-D', '__STDC_VERSION__=199901L', '-D', '__GNUC__=5',
          '-D', '_WIN32=1', '-D', 'REG_STARTEND=1']
FFROOT = r'D:\qiyuan_home\corpus\FFmpeg-n6.1.1'
FFFLAGS = ['-I', r'D:\qiyuan_home\corpus\ffmpeg_compat.h',
           '-D', '_WIN32=1', '-D', 'HAVE_AV_CONFIG_H=1']
# 负结果 A 的四个回归守卫文件（`表达式内重` 全局赋值支会让它们 SAME->DIFF）
FFGUARD = ['libavfilter/vf_scale.c', 'libavfilter/vf_overlay.c',
           'libavfilter/vf_colormap.c', 'libavfilter/vf_zoompan.c']


def run(cc, src, out, flags, env):
    return subprocess.run([cc, src, '-c', '-o', out] + flags, capture_output=True, env=env)


def link(cc, src, out, flags, env):
    return subprocess.run([cc, src, '-o', out] + flags, capture_output=True, env=env)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(ROOT, 'qcc_zh_v2.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(ROOT, a.cc)
    if not os.path.exists(cc):
        print('[环境] 找不到编译器: %s' % cc)
        return 2
    out = os.path.join(ROOT, '_t', '_crit2272')
    os.makedirs(out, exist_ok=True)
    base = dict(os.environ)
    base[_QCGEN] = 'legacy'
    base['QCC_RT_PATH'] = os.path.join(ROOT, 'srclib', 'qcc_rt.c')
    for k in [k for k in base if k.startswith('QCC_DBG') or k == 'QCC_DUMP']:
        base.pop(k, None)
    ir = dict(base)
    ir[_QCGEN] = 'ir'
    rc = 0
    # ① kwset.c 整 .o
    klo, kio = os.path.join(out, 'kw_a.o'), os.path.join(out, 'kw_b.o')
    r1 = run(cc, KW, klo, GFLAGS, base)
    r2 = run(cc, KW, kio, GFLAGS, ir)
    if r1.returncode or r2.returncode:
        print('[FAIL] kwset.c 编译失败 rc=%d/%d' % (r1.returncode, r2.returncode))
        rc = 1
    else:
        b1, b2 = open(klo, 'rb').read(), open(kio, 'rb').read()
        if b1 != b2:
            print('[FAIL] kwset.o 不一致: legacy %d B / IR %d B' % (len(b1), len(b2)))
            rc = 1
        else:
            print('[PASS] kwset.o 整文件一致 (%d B)' % len(b1))
    # ② asgnsub.c 字节一致 + 运行值
    alo, aio = os.path.join(out, 'as_a.o'), os.path.join(out, 'as_b.o')
    r3 = run(cc, AS, alo, [], base)
    r4 = run(cc, AS, aio, [], ir)
    if r3.returncode or r4.returncode:
        print('[FAIL] asgnsub.c 编译失败 rc=%d/%d' % (r3.returncode, r4.returncode))
        rc = 1
    else:
        b1, b2 = open(alo, 'rb').read(), open(aio, 'rb').read()
        if b1 != b2:
            print('[FAIL] asgnsub.o 不一致: legacy %d B / IR %d B' % (len(b1), len(b2)))
            rc = 1
        else:
            print('[PASS] asgnsub.o 整文件一致 (%d B)' % len(b1))
    # ②b 运行（两模式各链一次）
    le, ie = os.path.join(out, 'as_l.exe'), os.path.join(out, 'as_i.exe')
    r5 = link(cc, AS, le, [], base)
    r6 = link(cc, AS, ie, [], ir)
    if r5.returncode or r6.returncode:
        print('[FAIL] asgnsub 链接失败 rc=%d/%d' % (r5.returncode, r6.returncode))
        rc = 1
    else:
        o1 = subprocess.run([le], capture_output=True)
        o2 = subprocess.run([ie], capture_output=True)
        e1 = (o1.stdout or b'').decode('ascii', 'replace').strip()
        e2 = (o2.stdout or b'').decode('ascii', 'replace').strip()
        if e1 != '99' or e2 != '99':
            print('[FAIL] asgnsub 运行值 legacy=%r IR=%r（期望 99 = (p+3)[-1] 即 p[2]）' % (e1, e2))
            rc = 1
        else:
            print('[PASS] asgnsub 运行值 legacy=IR=99（与 gcc 一致）')
    # ③ 负结果 A 的回归守卫：四个 ffmpeg 文件整 .o 一致
    bad = []
    for rel in FFGUARD:
        src = os.path.join(FFROOT, rel.replace('/', os.sep))
        lo = os.path.join(out, os.path.basename(rel) + '.l.o')
        io_ = os.path.join(out, os.path.basename(rel) + '.i.o')
        r1 = run(cc, src, lo, FFFLAGS, base)
        r2 = run(cc, src, io_, FFFLAGS, ir)
        if r1.returncode or r2.returncode:
            print('[FAIL] %s 编译失败 rc=%d/%d' % (rel, r1.returncode, r2.returncode))
            bad.append(rel)
            rc = 1
            continue
        b1, b2 = open(lo, 'rb').read(), open(io_, 'rb').read()
        if b1 != b2:
            print('[FAIL] %s 不一致: legacy %d B / IR %d B' % (rel, len(b1), len(b2)))
            bad.append(rel)
            rc = 1
    if not bad:
        print('[PASS] 回归守卫 4/4 一致（vf_scale/overlay/colormap/zoompan）')
    return rc


if __name__ == '__main__':
    sys.exit(main())
