# -*- coding: utf-8 -*-
"""判据：刀2260 —— 静态结构体成员写的目标地址（lea [rip+域偏]，bloom.c）。

用法: python scripts/check_ir_static_member_store.py [--cc qcc_zh_v2.exe]

病灶（git bloom.c `get_or_compute_bloom_filter` 里的 `DIFF_QUEUE_CLEAR(&diff_queued_diff)`，
首差 0x197d5）：
  `diff_queued_diff.queue = NULL` 的目标是**静态结构体**的成员。legacy 的静态成员基走
  `静态额外偏 = 域偏; 度一(静态位移(偏移, 1) - 1)`（字段偏移折进 RIP disp）⟹ `lea rax,[rip]`。
  IR 抽存 态22 的兜底把该变量节点交给 `IR发节点` 重放，而它没有 L1 载体（legacy 从不
  `码生成` 它）⟹ 兜底 `码生成` 按静态**读**发 `mov eax,[rip]` ⟹ 目标地址变成读到的值。

修法：态22 回放的真实发射点，对「基是静态变量 + 点号成员」直接复刻 legacy 原语
（`静态额外偏 = 域偏; 度一(静态位移(查变量, 1) - 1)`），并置 `折偏22` 跳过随后的 `尾浅`
（域偏已折进 disp）。

通过条件：`bloom.c` 的 legacy / IR .o **整文件字节相同**（旧 pin 为 DIFF，首差 0x197d5）。
"""
from qcc_codegen import ENV_VAR as _QCGEN
import argparse
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GIT = r'C:\Users\Administrator\Desktop\git-2.45.2'
SRC = os.path.join(GIT, 'bloom.c')
FLAGS = ['-I', r'C:\Users\Administrator\Desktop\qiyuan-jiayan\compat_prelude.h',
         '-I', os.path.join(GIT, 'compat', 'regex'),
         '-I', GIT,
         '-D', '__STDC_VERSION__=199901L', '-D', '__GNUC__=5',
         '-D', '_WIN32=1', '-D', 'REG_STARTEND=1']


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(ROOT, 'qcc_zh_v2.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(ROOT, a.cc)
    if not os.path.exists(cc):
        print('[环境] 找不到编译器: %s' % cc)
        return 2
    if not os.path.exists(SRC):
        print('[环境] 找不到语料: %s' % SRC)
        return 2
    out = os.path.join(ROOT, '_t', '_crit2260')
    os.makedirs(out, exist_ok=True)
    base = dict(os.environ)
    base[_QCGEN] = 'legacy'
    base['QCC_RT_PATH'] = os.path.join(ROOT, 'srclib', 'qcc_rt.c')
    for k in [k for k in base if k.startswith('QCC_DBG') or k == 'QCC_DUMP']:
        base.pop(k, None)
    lo, io_ = os.path.join(out, 'a.o'), os.path.join(out, 'b.o')
    r1 = subprocess.run([cc, SRC, '-c', '-o', lo] + FLAGS, capture_output=True, env=base)
    env2 = dict(base)
    env2[_QCGEN] = 'ir'
    r2 = subprocess.run([cc, SRC, '-c', '-o', io_] + FLAGS, capture_output=True, env=env2)
    if r1.returncode or r2.returncode:
        print('[环境] 编译失败 rc=%d/%d' % (r1.returncode, r2.returncode))
        return 2
    b1, b2 = open(lo, 'rb').read(), open(io_, 'rb').read()
    if b1 != b2:
        print('[FAIL] .o 不一致: legacy %d B / IR %d B' % (len(b1), len(b2)))
        return 1
    print('[PASS] bloom.o 整文件一致 (%d B)' % len(b1))
    return 0


if __name__ == '__main__':
    sys.exit(main())
