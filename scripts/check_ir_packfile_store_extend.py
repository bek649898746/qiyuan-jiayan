# -*- coding: utf-8 -*-
"""判据：指针基成员写（`p->f = v`，f 为 8 字节、v 是 32 位但有 64 位标注的变量）必须补符号扩展（刀2287）。

病灶（pin 948F80FA 修）：
  态10 回放里 `存扩[节]=0`（该站点首遍没走 扩32）且源是值引用 ⟹ `扩32(源)`
  在重放期只读 `值表扩`（未落表）⟹ 不发 `movsxd`；而 legacy 的扩展来自
  右值节点自身的 `节长标`（该变量被标成 64 位，但载入仍是 4 字节）。
  实测 git `packfile.c` `use_pack` 首差 0x1bc47：L `movsxd rax,eax` / I `push rax`。

判据：git `packfile.c` 双后端整文件 `.o` 一致。
"""
from qcc_codegen import ENV_VAR as _QCGEN
import argparse
import hashlib
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GIT = r'C:\Users\Administrator\Desktop\git-2.45.2'
SRC = os.path.join(GIT, 'packfile.c')
GFLAGS = ['-I', os.path.join(ROOT, 'compat_prelude.h'),
          '-I', os.path.join(GIT, 'compat', 'regex'), '-I', GIT,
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
    out = os.path.join(ROOT, '_t', '_crit_packfile_ext')
    os.makedirs(out, exist_ok=True)
    base = dict(os.environ)
    base[_QCGEN] = 'legacy'
    base['QCC_RT_PATH'] = os.path.join(ROOT, 'srclib', 'qcc_rt.c')
    for k in [k for k in base if k.startswith('QCC_DBG') or k == 'QCC_DUMP']:
        base.pop(k, None)
    ir = dict(base)
    ir[_QCGEN] = 'ir'
    lo = os.path.join(out, 'packfile.l.o')
    io_ = os.path.join(out, 'packfile.i.o')
    r1 = subprocess.run([cc, SRC, '-c', '-o', lo] + GFLAGS, capture_output=True, env=base)
    r2 = subprocess.run([cc, SRC, '-c', '-o', io_] + GFLAGS, capture_output=True, env=ir)
    if r1.returncode or r2.returncode:
        print('[FAIL] 编译失败 rc=%d/%d' % (r1.returncode, r2.returncode))
        print(r1.stderr.decode('utf-8', 'replace')[-800:])
        print(r2.stderr.decode('utf-8', 'replace')[-800:])
        return 1
    b1, b2 = open(lo, 'rb').read(), open(io_, 'rb').read()
    if b1 != b2:
        print('[FAIL] packfile.o 不一致: legacy %d B / IR %d B' % (len(b1), len(b2)))
        return 1
    print('[PASS] packfile.o 整文件一致 (%d B, %s)' % (len(b1), hashlib.sha256(b1).hexdigest()[:8]))
    return 0


if __name__ == '__main__':
    sys.exit(main())
