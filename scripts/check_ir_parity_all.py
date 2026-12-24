# -*- coding: utf-8 -*-
"""IR ↔ legacy `.o` 同源回归套（只跑「两路 .o 全量 hash 相同」型判据）。

用法：python scripts/check_ir_parity_all.py [--cc qcc_zh_v2.exe]

收录口径：**只收**「对同一 .c 分别用 legacy / `_QCGEN=ir` 编译、断言两份 `.o` 的
SHA256 相同」的判据（都接受 `--cc`）。SSA / verifier / 表注释 / 值计数等**结构性**
判据不收（它们与 `.o` 字节同源无关，且部分不接受 `--cc`）。
"""
from qcc_codegen import ENV_VAR as _QCGEN
import argparse
import os
import subprocess
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

CASES = [
    'check_ir_gap_shift.py',        # 刀2058b 缺口插入后的槽位右移
    'check_ir_deref_extend.py',     # 刀2059 8 字节解引用写的符号扩展
    'check_ir_reloc_dedup.py',      # 刀2060 重定位表按段次去重
    'check_ir_rerun_argwidth.py',   # 刀2061d 重跑实参压栈宽度
    'check_ir_vla_alloc.py',        # 刀2062 VLA 动态栈分配
    'check_ir_struct_addr.py',      # 刀2064 结构体局部取址第三态
    'check_ir_push_snapshot.py',    # 刀2077/2080/2085 推数域对齐 + 地址口径
    'check_ir_struct_copy.py',      # 刀2100 结构体字段整体赋值（态39）
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default='qcc_zh_v2.exe')
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(REPO, a.cc)
    if not os.path.isfile(cc):
        print('SKIP（cc 缺失：%s）' % cc)
        return 0
    bad = 0
    for name in CASES:
        p = os.path.join(REPO, 'scripts', name)
        if not os.path.isfile(p):
            print('SKIP %-32s（脚本缺失）' % name)
            continue
        r = subprocess.run([sys.executable, '-X', 'utf8', p, '--cc', a.cc],
                           capture_output=True, cwd=REPO,
                           env=dict(os.environ, PYTHONIOENCODING='utf-8'))
        out = ((r.stdout or b'') + (r.stderr or b'')).decode('utf-8', 'replace').strip().split('\n')
        last = out[-1] if out else ''
        st = 'PASS' if r.returncode == 0 else 'FAIL'
        print('%-4s %-32s %s' % (st, name, last[:80]))
        if r.returncode != 0:
            bad += 1
    print('判据结果: %s（%d 个，失败 %d）' % ('PASS' if bad == 0 else 'FAIL', len(CASES), bad))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
