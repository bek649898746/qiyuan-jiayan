# -*- coding: utf-8 -*-
"""判据：链式双精度赋值 `a = b = expr` 的表达式值（当前红）。

用法: python scripts/check_assign_value_float.py [--cc qcc_zh_v2.exe]

病灶（2026-12-13 刀2272 侦察时发现，两后端同形，属 legacy 侧既有真错码）：
  `_t/chaindbl.c`: `a = b = 2.5 * 3.0;`
  legacy/IR 均输出 `0.00 7.50`（gcc 期望 `7.50 7.50`）。
  汇编：内层赋值把乘积存进 b（movsd），外层目标却用整数残值
  `mov eax, ebx; cvtsi2sd xmm0, rax` 重新转换 ⟹ a 得 0.0。
  根因：赋值表达式在浮点上下文里没有把「已赋的双精度值」当作表达式值
  （`节点浮性` / `表达式是否浮` 不建模 节点_赋值；`码生成浮` 落整数提升通道）。

通过条件（修复后）：
  ① 两模式可执行文件输出均为 `7.50 7.50`；
  ② 两模式整 .o 字节相同。
"""
from qcc_codegen import ENV_VAR as _QCGEN
import argparse
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, '_t', 'chaindbl.c')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(ROOT, 'qcc_zh_v2.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(ROOT, a.cc)
    if not os.path.exists(cc):
        print('[环境] 找不到编译器: %s' % cc)
        return 2
    out = os.path.join(ROOT, '_t', '_crit_assign_value')
    os.makedirs(out, exist_ok=True)
    base = dict(os.environ)
    base[_QCGEN] = 'legacy'
    base['QCC_RT_PATH'] = os.path.join(ROOT, 'srclib', 'qcc_rt.c')
    for k in [k for k in base if k.startswith('QCC_DBG') or k == 'QCC_DUMP']:
        base.pop(k, None)
    ir = dict(base)
    ir[_QCGEN] = 'ir'
    rc = 0
    objs = {}
    for tag, env in (('legacy', base), ('ir', ir)):
        exe = os.path.join(out, 'cd_%s.exe' % tag)
        obj = os.path.join(out, 'cd_%s.o' % tag)
        r1 = subprocess.run([cc, SRC, '-c', '-o', obj], capture_output=True, env=env)
        r2 = subprocess.run([cc, SRC, '-o', exe], capture_output=True, env=env)
        if r1.returncode or r2.returncode:
            print('[FAIL] %s 编译失败 rc=%d/%d' % (tag, r1.returncode, r2.returncode))
            rc = 1
            continue
        objs[tag] = open(obj, 'rb').read()
        p = subprocess.run([exe], capture_output=True)
        txt = (p.stdout or b'').decode('ascii', 'replace').strip()
        if txt != '7.50 7.50':
            print('[FAIL] %s 运行值 %r（期望 7.50 7.50；现状 a = b = expr 的外层目标取整数残值）'
                  % (tag, txt))
            rc = 1
        else:
            print('[PASS] %s 运行值 7.50 7.50' % tag)
    if len(objs) == 2 and objs['legacy'] != objs['ir']:
        print('[FAIL] 两模式 .o 不一致: legacy %d B / IR %d B'
              % (len(objs['legacy']), len(objs['ir'])))
        rc = 1
    elif len(objs) == 2:
        print('[PASS] 两模式 .o 一致 (%d B)' % len(objs['legacy']))
    return rc


if __name__ == '__main__':
    sys.exit(main())
