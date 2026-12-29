# -*- coding: utf-8 -*-
"""判据：态27 基=增减（`(p++)->f` / `(p--)->f`）的地址外壳与 legacy `内存地址(增减)` 同源（刀2335）

病灶（IR 侧少字节，_t/t93b.c；tinycc `x86_64-gen.c` gtst_addr 0x7695）：
`(vtop--)->c.i`（成员/箭头 基是增减）：
- legacy 端口径 `内存地址(成员)` → `内存地址(增减)`：`码生成(增减)`（含备忘物化存）+
  `反附(__pinc_) + 取帧址`，再 `缓劣` + `尾浅`；
- IR 回放：成员/箭头节点（基=增减）没有 L1 载体（`内存地址` 表达式基分支原不含 增减），
  落兜底 `重跑 码生成(成员)` → 走简单箭头分支 `码生成值(增减)`，少 store 与 lea/load 外壳。

修法：
  1. `内存地址` 成员分支的表达式基登记条件补 `节点_增减 / 节点_前置增减`（态27）；
  2. 态27 回放基是增减时，在 `IR发节点(基27)`（回放增减缓存段）后按 legacy 同序补发
     `反附(__pinc_) + 取帧址`。

判据：
  1. `_t/t93b.c`（`inv ^= (vtop--)->c.i;`）双路 `.o` 一致；
  2. `_t/t97.c`（循环内 `(Lg->top.p++)->val.tt_ = 0;` —— 态22 探测捕获跨度 `内建回放(目)`
     与态27 的重叠去重守卫：state22 probe path skips `内建回放(目)` when base node is state27
     and emits the layer's field offset itself）；
  3. tinycc `x86_64-gen.c`（修前首差 0x7695）双路 `.o` 一致；
  4. 守卫 `i386-asm.c` 双路 `.o` 一致。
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
    ('t93b.c', os.path.join(ROOT, '_t', 't93b.c'), []),
    ('t97.c', os.path.join(ROOT, '_t', 't97.c'), []),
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
    out = os.path.join(ROOT, '_t', '_crit_state27_inc_member')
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
