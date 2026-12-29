# -*- coding: utf-8 -*-
"""判据：态26 宽8 成员读补 legacy 死 movsd（浮死链快照）与 state6 同源（刀2336）

病灶（IR 侧少字节，_t/t94.c；tinycc `tccgen.c` gen_cast `vtop->c.ld = vtop->c.d;` 首差 0xef02）：
- legacy `节点_成员` 嵌套链支（L41651 宽8 / L41653）在 `节点浮性(数,-1)` 为真时先发一条
  `movsd xmm0,[rax]` 死载并落 `浮死链[数]=1` 快照，随后仍发整数 `缓劣`；
- IR 态26 回放宽8 支（`宽26 == 8`）只发 `缓劣`，未消费 `浮死链[节]`（state6 已在刀2315 消费）。

修法：态26 `宽26 == 8` 支在 `中发(缓劣)` 前按 `浮死链[节] != 0` 补发 `movsd xmm0,[r0]`。

判据：
  1. `_t/t94.c`（`vtop->c.ld = vtop->c.d` / `= vtop->c.f` / `c.i = c.ld`）双路 `.o` 一致；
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
    ('t94.c', os.path.join(ROOT, '_t', 't94.c'), []),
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
    out = os.path.join(ROOT, '_t', '_crit_state26_dead_movsd')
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
