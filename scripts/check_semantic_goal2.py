#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""check_semantic_goal2 — goal2 差分发现缺陷的最小复现判据 (gcc 输出 == qcc 输出).

覆盖 10 个语义锚 (tools/semantic_anchors/anchors/42..51):
  42 ternary usual arithmetic conversions (signed/unsigned 混合)
  43 sizeof((T)expr) 转型表达式 解析与宽度
  44 8 字节结构体 按值传参 (8B 槽 不得 movsxd 截断)
  45 _Bool 转换归一 (整数/浮点 非零→1)
  46 f/F 后缀 float 字面量 按 float32 舍入
  47 (float) 转型 按 float32 舍入
  48 声明位 token-paste 宏展开 (类型名 CAT(v,1) = 5;)
  49 循环内解引用写逗号 RHS 的 IR 捕获窗保留左副作用
  50 _Bool 指针初始化/逗号指针/数组初始化归一（gcc 差分）
  51 _Bool 赋值转换归一（结构体成员/聚合初始化/数组元素/形参/返回值/全局标量/解引用写/typedef/指针算术写/++--/相邻位域）
每锚 同时 跑 legacy 与 IR 两路 (_QCGEN 未设 / =ir), 两路均须 gcc 输出逐字符一致。
用法: python scripts/check_semantic_goal2.py [--cc qcc_zh_v2.exe]
退出码: 0 全过 / 1 有失败
"""
from qcc_codegen import ENV_VAR as _QCGEN
import os, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUNNER = os.path.join(ROOT, 'tools', 'semantic_anchors', 'run_anchors.py')
PREFIXES = ['42_', '43_', '44_', '45_', '46_', '47_', '48_', '49_', '50_', '51_']

def main():
    cc = 'qcc_zh_v2.exe'
    argv = sys.argv[1:]
    if '--cc' in argv:
        cc = argv[argv.index('--cc') + 1]
    cc_path = cc if os.path.isabs(cc) else os.path.join(ROOT, cc)
    if not os.path.exists(cc_path):
        print('[SKIP] 缺编译器: %s' % cc_path)
        return 2
    ok = True
    for mode in ('legacy', 'ir'):
        env = dict(os.environ)
        if mode == 'ir':
            env[_QCGEN] = 'ir'
        else:
            env[_QCGEN] = 'legacy'
        cmd = [sys.executable, '-X', 'utf8', RUNNER, '--cc', cc_path] + PREFIXES
        r = subprocess.run(cmd, cwd=ROOT, capture_output=True, env=env, timeout=600)
        out = ((r.stdout or b'') + (r.stderr or b'')).decode('utf-8', 'replace')
        print('=== %s rc=%d ===' % (mode, r.returncode))
        print(out)
        if r.returncode != 0 or 'FAIL=0' not in out.replace(' ', '') and 'PASS=10' not in out.replace(' ', ''):
            # runner summary prints PASS=10 with no FAIL tokens on success
            if r.returncode != 0 or 'PASS=10' not in out.replace(' ', ''):
                ok = False
    print('SEMANTIC_GOAL2: %s' % ('PASS' if ok else 'FAIL'))
    return 0 if ok else 1

if __name__ == '__main__':
    sys.exit(main())
