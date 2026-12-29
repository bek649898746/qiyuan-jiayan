# -*- coding: utf-8 -*-
"""判据：大构值(>8B)三元结构体赋值回放走 sret 目标块拷贝（刀2337）

病灶（IR 侧错形，_t/t99.c；tinycc tccgen.c expr_cond `type = bt1==VT_STRUCT ? type1 : type2` 0x22274）：
- legacy `节点_三元` 对 `节值表[节] > 0 && 类型表[构序].尺寸 > 8` 逐分支调 `构值存目标`
  （源地址/目标 sret `lea`/`深利(尺寸)` 整块拷贝）；
- IR `抽选择` 回放只处理 `小构T (<=8B)` 与标量分支，缺 `大构T (>8B)` 分支 ⟹ 分支变量被当标量
  4 字节载、整块拷贝丢失。

修法：
  1. 新增 `构值存目标IR(计, 构序)`（legacy `构值存目标` 的 IR 镜像，源地址用 `构值源址IR`，
     目标用 `码生成结构返偏移/静态/间接`，`深利(尺寸)`）；
  2. `抽选择` 回放算 `大构T`，真/假分支走 `构值存目标IR`，并跳过标量分支的 节长标/扩32/浮比转。

判据：
  1. `_t/t99.c`（if 内 `type = bt1 == 6 ? type1 : type2;`，CType 16B）双路 `.o` 一致；
  2. 守卫 tinycc `x86_64-gen.c`、`i386-asm.c` 双路 `.o` 一致。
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
    ('t99.c', os.path.join(ROOT, '_t', 't99.c'), []),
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
    out = os.path.join(ROOT, '_t', '_crit_ternary_struct_copy')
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
