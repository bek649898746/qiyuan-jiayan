# -*- coding: utf-8 -*-
"""判据：态10 指针基成员写源的 64 位扩展不得对无符号源补 movsxd（刀2333）

病灶（IR 侧错形，_t/t91b.c）：
`struct S { int a; size_t bytes; }; void f(struct S *s, unsigned long insize) {
      s->bytes = (size_t)insize; }`
- legacy：`mov eax, [rbp-0x111c]`（32 位载入自带零扩展）+ `push rax`
- IR（修前）：`mov eax, [rbp-0x111c]` + `movsxd rax, eax` + `push rax`

根因：态10（`p->f = v` 指针基成员写）回放支的「源 AST 节点 节长标 且 值宽<8」补扩展判据
只看了 `节长标[源A10]`（刀2287），没有排除无符号源；legacy 的 `扩32` 判据是
`!节长标 && !节无符号 && !表达式是否无符号` 才发符号扩展。`unsigned long insize`（4B）
→ `size_t`（8B 无符号）时模式 节长标=1/节无符号=1，legacy 不发、IR 多发 movsxd
（真错码：值 ≥ 0x80000000 时高位被填 0xFFFFFFFF；jdatasrc.c jpeg_mem_src 0x165b）。
修法：补 `!节无符号[源A10] && !表达式是否无符号(源A10)`，与 legacy 扩32 同源。

判据：
  1. `_t/t91b.c`（unsigned long / unsigned int → size_t 成员存）双路 `.o` 一致；
  2. 守卫 `_t/t91.c`（4B unsigned long 字段存）、libjpeg jdatasrc.c（修前首差 0x165b）、
     git packfile.c（刀2287 原案，signed 源仍需 movsxd）。
"""
from qcc_codegen import ENV_VAR as _QCGEN
import argparse
import hashlib
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
C = r'D:\qiyuan_home\corpus'
JPEG = os.path.join(C, 'libjpeg-turbo-3.0.3')
GIT = r'C:\Users\Administrator\Desktop\git-2.45.2'
GITF = ['-I', os.path.join(ROOT, 'compat_prelude.h'), '-I', os.path.join(GIT, r'compat\regex'),
        '-I', GIT, '-D', '__STDC_VERSION__=199901L', '-D', '__GNUC__=5',
        '-D', '_WIN32=1', '-D', 'REG_STARTEND=1']

TARGETS = [
    ('t91b.c', os.path.join(ROOT, '_t', 't91b.c'), []),
    ('t91.c', os.path.join(ROOT, '_t', 't91.c'), []),
    ('jdatasrc.c', os.path.join(JPEG, 'jdatasrc.c'), ['-I', JPEG]),
    ('packfile.c', os.path.join(GIT, 'packfile.c'), GITF),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(ROOT, 'qcc_zh_v2.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(ROOT, a.cc)
    if not os.path.exists(cc):
        print('[错误] 找不到编译器: %s' % cc)
        return 2
    out = os.path.join(ROOT, '_t', '_crit_unsigned_store_ext')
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
