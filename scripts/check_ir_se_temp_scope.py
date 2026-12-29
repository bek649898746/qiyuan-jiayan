# -*- coding: utf-8 -*-
"""判据：刀2271 —— GNU 语句表达式 `__se_` 临时 必须落进块的变量范围。

用法: python scripts/check_ir_se_temp_scope.py [--cc qcc_zh_v2.exe]

病灶：
  `int x = ({ int a = 5; a + 1; });`（最小复现 `_t/se1.c`）在 IR 下直接
  `[ERR] IR-BACKEND-UNIMPL: 存储形态未支持`。根因：`__se_<块>` 临时在 `块()` 解析
  **之后**才创建，而块的可见范围 `节值表[块]` 在块尾已定（码生成 `旁得 = 节值表-1`）
  ⟹ 临时在范围外 ⟹ 码生成期 `查变量/查活变量/值查变` 全不可见 ⟹ `值源位` 回落成
  节点号 ⟹ `抽存` 无态 ⟹ 重跑 legacy 再撞同一 store。

修法：
  语句表达式降级处，登记临时后把 `节值表[块]` 扩到 `变量数 + 1`
  （此刻无其它新声明 ⟹ 不泄漏后续条目）。

通过条件：
  ① `_t/se1.c` 两模式整 .o 字节相同；
  ② git kwset.c 在 IR 下**编译成功**（不再 UNIMPL；字节另属别的缺口）。
"""
from qcc_codegen import ENV_VAR as _QCGEN
import argparse
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GIT = r'C:\Users\Administrator\Desktop\git-2.45.2'
KW = os.path.join(GIT, 'kwset.c')
SE = os.path.join(ROOT, '_t', 'se1.c')
GFLAGS = ['-I', os.path.join(ROOT, 'compat_prelude.h'),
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
    out = os.path.join(ROOT, '_t', '_crit2271')
    os.makedirs(out, exist_ok=True)
    base = dict(os.environ)
    base[_QCGEN] = 'legacy'
    base['QCC_RT_PATH'] = os.path.join(ROOT, 'srclib', 'qcc_rt.c')
    for k in [k for k in base if k.startswith('QCC_DBG') or k == 'QCC_DUMP']:
        base.pop(k, None)
    rc = 0
    # ① se1.c 字节一致
    lo, io_ = os.path.join(out, 'se_a.o'), os.path.join(out, 'se_b.o')
    r1 = subprocess.run([cc, SE, '-c', '-o', lo], capture_output=True, env=base)
    env2 = dict(base)
    env2[_QCGEN] = 'ir'
    r2 = subprocess.run([cc, SE, '-c', '-o', io_], capture_output=True, env=env2)
    if r1.returncode or r2.returncode:
        print('[FAIL] se1.c 编译失败 rc=%d/%d' % (r1.returncode, r2.returncode))
        rc = 1
    else:
        b1, b2 = open(lo, 'rb').read(), open(io_, 'rb').read()
        if b1 != b2:
            print('[FAIL] se1.o 不一致: legacy %d B / IR %d B' % (len(b1), len(b2)))
            rc = 1
        else:
            print('[PASS] se1.o 整文件一致 (%d B)' % len(b1))
    # ② kwset.c IR 编译成功（不再 UNIMPL）
    klo = os.path.join(out, 'kw_a.o')
    r3 = subprocess.run([cc, KW, '-c', '-o', klo] + GFLAGS, capture_output=True, env=base)
    env3 = dict(base)
    env3[_QCGEN] = 'ir'
    kio = os.path.join(out, 'kw_b.o')
    r4 = subprocess.run([cc, KW, '-c', '-o', kio] + GFLAGS, capture_output=True, env=env3)
    if r4.returncode:
        print('[FAIL] kwset.c IR 编译失败 rc=%d（应已不再 UNIMPL）' % r4.returncode)
        print((r4.stderr or b'').decode('utf-8', 'replace')[-600:])
        rc = 1
    else:
        print('[PASS] kwset.c IR 编译成功（不再 UNIMPL）')
    return rc


if __name__ == '__main__':
    sys.exit(main())
