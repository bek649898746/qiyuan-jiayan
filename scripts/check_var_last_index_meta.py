# -*- coding: utf-8 -*-
"""判据：全局声明元数据写 `变量末序` 而非 `变量数 - 1`（刀2338）

病灶（legacy 真错码 —— 复用条目改写前一个变量元数据；tinycc tccgen.c decl_initializer_alloc
`vla_sp_loc = addr;` 被编成 48 字节结构体块拷贝，修前首差 0x2b1ee）：
- `tcc.h` 已声明 `ST_DATA SValue __vstack[1+VSTACK_SIZE], *vtop, *pvtop;`；
  `tccgen.c` 在声明 `int vla_sp_loc;` 之后再次声明同一组变量。
- 登记函数 `中退` / `变量静态` 在复用已有条目时**不增 `变量数`**（`变量末序` 才指向被复用条目），
  而声明路径后续元数据写死 `变量表[变量数 - 1]` ⟹ 写到上一个新条目 `vla_sp_loc`：
  `型序标` 被写成 SValue=71（size 48）⟹ `vla_sp_loc = addr` 判成构值目标 ⟹ 48B 块拷贝
  （覆盖相邻全局；gcc 金标准 4 字节标量存）。
- 同类：`定类型` 用 `变量数 - 1`、`变量末序` 未在 变偏指/中退/末午 的复用/新建路径维护。

修法：
  1. `变量末序` 在 变偏指（复用/新建）、中退（新建）、末午 维护；
  2. `定类型` 目标取 `变量末序`；
  3. 全局声明元数据区间（32300-32660）`变量数 - 1` → `变量末序`。

判据：
  1. tinycc `tccgen.c`（decl_initializer_alloc 修复后整文件 legacy==IR）双路 `.o` 一致；
  2. 守卫 `x86_64-gen.c`、`i386-asm.c` 双路 `.o` 一致。
"""
from qcc_codegen import ENV_VAR as _QCGEN
import argparse
import hashlib
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TCCROOT = r'D:\qiyuan_home\corpus\tinycc-release_0_9_27'
TCC = ['-I', TCCROOT]

TARGETS = [
    ('tccgen.c', os.path.join(TCCROOT, 'tccgen.c'), TCC),
    ('x86_64-gen.c', os.path.join(TCCROOT, 'x86_64-gen.c'), TCC),
    ('i386-asm.c', os.path.join(TCCROOT, 'i386-asm.c'), TCC),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(ROOT, 'qcc_zh_v2.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(ROOT, a.cc)
    if not os.path.exists(cc):
        print('[错误] 找不到编译器: %s' % cc)
        return 2
    out = os.path.join(ROOT, '_t', '_crit_var_last_index_meta')
    os.makedirs(out, exist_ok=True)
    base = dict(os.environ)
    base[_QCGEN] = 'legacy'
    base['QCC_RT_PATH'] = os.path.join(ROOT, 'srclib', 'qcc_rt.c')
    for k in [k for k in base if k.startswith('QCC_DBG') or k == 'QCC_DUMP']:
        base.pop(k, None)
    ir = dict(base)
    ir[_QCGEN] = 'ir'
    bad = 0
    for fn, src, flags in TARGETS:
        if not os.path.exists(src):
            print('[错误] 找不到 %s' % src)
            bad = 1
            continue
        flo = os.path.join(out, fn + '.l.o')
        fio = os.path.join(out, fn + '.i.o')
        r1 = subprocess.run([cc, src, '-c', '-o', flo] + flags, capture_output=True, env=base)
        r2 = subprocess.run([cc, src, '-c', '-o', fio] + flags, capture_output=True, env=ir)
        if r1.returncode or r2.returncode:
            print('[FAIL] %s 编译失败 rc=%d/%d' % (fn, r1.returncode, r2.returncode))
            print((r1.stderr or b'').decode('utf-8', 'replace')[-400:])
            print((r2.stderr or b'').decode('utf-8', 'replace')[-400:])
            bad = 1
            continue
        b1, b2 = open(flo, 'rb').read(), open(fio, 'rb').read()
        if b1 != b2:
            print('[FAIL] %s .o 不一致 legacy %d B (%s) / IR %d B (%s)' % (
                fn, len(b1), hashlib.sha256(b1).hexdigest()[:8],
                len(b2), hashlib.sha256(b2).hexdigest()[:8]))
            bad = 1
        else:
            print('[PASS] %s .o 整文件一致 (%d B, %s)' % (
                fn, len(b1), hashlib.sha256(b1).hexdigest()[:8]))
    return bad


if __name__ == '__main__':
    sys.exit(main())
