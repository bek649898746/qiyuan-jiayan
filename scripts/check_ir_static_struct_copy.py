# -*- coding: utf-8 -*-
"""判据：静态构值目标 ← 左值构值表达式 的整块拷贝（刀2277）。

用法: python scripts/check_ir_static_struct_copy.py [--cc qcc_zh_v2.exe]

病灶（git builtin/blame.c `cmd_blame`，首差 0x26251）：
  `blame_date_mode = revs.date_mode;`（静态 struct ← 局部 struct 成员）
  legacy：`lea [rip]（目标）→ push → lea 源 → pop rbx → 深利(宽)` 整块拷贝；
  IR：目标登记被 `!变量是否静态(变名)` 守卫排除 ⟹ 落标量兜底，把源**地址**存进静态（8B）。
  修：态35 登记收静态目标（`浮性 bit5=32`），回放目标走 `缺捌`(RIP 相对)。

通过条件：
  ① git builtin/blame.c 两模式整 .o 一致；
  ② `_t/static_struct.c` 两模式一致且运行值 `11 22`。
"""
from qcc_codegen import ENV_VAR as _QCGEN
import argparse
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GIT = r'C:\Users\Administrator\Desktop\git-2.45.2'
BLAME = os.path.join(GIT, 'builtin', 'blame.c')
REPRO = os.path.join(ROOT, '_t', 'static_struct.c')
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
    out = os.path.join(ROOT, '_t', '_crit_static_struct')
    os.makedirs(out, exist_ok=True)
    base = dict(os.environ)
    base[_QCGEN] = 'legacy'
    base['QCC_RT_PATH'] = os.path.join(ROOT, 'srclib', 'qcc_rt.c')
    for k in [k for k in base if k.startswith('QCC_DBG') or k == 'QCC_DUMP']:
        base.pop(k, None)
    ir = dict(base)
    ir[_QCGEN] = 'ir'
    rc = 0
    # ① blame.c 整 .o
    lo, io_ = os.path.join(out, 'bl_l.o'), os.path.join(out, 'bl_i.o')
    r1 = subprocess.run([cc, BLAME, '-c', '-o', lo] + GFLAGS, capture_output=True, env=base)
    r2 = subprocess.run([cc, BLAME, '-c', '-o', io_] + GFLAGS, capture_output=True, env=ir)
    if r1.returncode or r2.returncode:
        print('[FAIL] blame.c 编译失败 rc=%d/%d' % (r1.returncode, r2.returncode))
        rc = 1
    else:
        b1, b2 = open(lo, 'rb').read(), open(io_, 'rb').read()
        if b1 != b2:
            print('[FAIL] blame.o 不一致: legacy %d B / IR %d B' % (len(b1), len(b2)))
            rc = 1
        else:
            print('[PASS] blame.o 整文件一致 (%d B)' % len(b1))
    # ② 最小复现
    slo, sio = os.path.join(out, 'ss_l.o'), os.path.join(out, 'ss_i.o')
    s1 = subprocess.run([cc, REPRO, '-c', '-o', slo], capture_output=True, env=base)
    s2 = subprocess.run([cc, REPRO, '-c', '-o', sio], capture_output=True, env=ir)
    if s1.returncode or s2.returncode:
        print('[FAIL] static_struct.c 编译失败 rc=%d/%d' % (s1.returncode, s2.returncode))
        return 1
    if open(slo, 'rb').read() != open(sio, 'rb').read():
        print('[FAIL] static_struct.o 不一致')
        rc = 1
    else:
        print('[PASS] static_struct.o 一致 (%d B)' % len(open(slo, 'rb').read()))
    for tag, env in (('legacy', base), ('ir', ir)):
        exe = os.path.join(out, 'ss_%s.exe' % tag)
        r = subprocess.run([cc, REPRO, '-o', exe], capture_output=True, env=env)
        if r.returncode:
            print('[FAIL] %s 链接失败' % tag)
            rc = 1
            continue
        p = subprocess.run([exe], capture_output=True)
        txt = (p.stdout or b'').decode('ascii', 'replace').strip()
        if txt != '11 22':
            print('[FAIL] %s 运行值 %r（期望 11 22）' % (tag, txt))
            rc = 1
        else:
            print('[PASS] %s 运行值 11 22' % tag)
    return rc


if __name__ == '__main__':
    sys.exit(main())
