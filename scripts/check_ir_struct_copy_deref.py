# -*- coding: utf-8 -*-
"""刀2138 「结构体值变量 ← 同类型指针解引用」整块拷贝回归判据。

病灶：`newinfo = *info;`（git merge-ort.c `collect_merge_info_callback`，`b = *p`）。
legacy 在赋值 =40448 分支按「目标自己类型、源是同类型指针解引用」发整块拷贝
（`[缺捌|副失 基偏] → push &b → [免解:] 源指针值 → pop rbx → 深利(结构体尺寸)`）；
IR 无载体 ⟹ 抽存通用路径按 `值表宽>=8` 只发 8 字节存
（把 info 指针写进 b 首字段，整结构体未拷）——**真错码**。

修法（刀2138）：新增存态 42（键 = 赋值节点 `暂弊[节].元`，因目标是值引用、`存属[]` 只到 缓集）；
回放与 legacy 逐句同序。

判据（最小复现，要求两后端 .o 逐字节相同 + 两后端产物真跑）：
  · `_t/struct_copy_deref4.c`：`if (flag) { b = *p; ... }`（函数作用域声明 + 块内赋值 —
    **块外赋值不会触发**旧缺陷，故必须保留 if 块）；
  · 守卫：`git/refs.c`、`git/list-objects.c` 整 `.o` 逐字节相同。

用法：python scripts/check_ir_struct_copy_deref.py [--cc qcc_zh_v2.exe]
"""
from qcc_codegen import ENV_VAR as _QCGEN
import argparse
import hashlib
import os
import subprocess
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GIT = os.environ.get('GIT_SRC') or r'C:\Users\Administrator\Desktop\git-2.45.2'
FLAGS_GIT = ['-I', os.path.join(REPO, 'compat_prelude.h'), '-I', os.path.join(GIT, 'compat', 'regex'),
             '-I', GIT, '-D', '__STDC_VERSION__=199901L', '-D', '__GNUC__=5',
             '-D', '_WIN32=1', '-D', 'REG_STARTEND=1']
REPRO = os.path.join(REPO, '_t', 'struct_copy_deref4.c')


def h(p):
    return hashlib.sha256(open(p, 'rb').read()).hexdigest()


def run(cc, args, ir):
    e = dict(os.environ)
    if ir:
        e[_QCGEN] = 'ir'
    else:
        e[_QCGEN] = 'legacy'
    return subprocess.run([cc] + args, capture_output=True, env=e)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(REPO, 'qcc_zh_v2.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(REPO, a.cc)
    if not os.path.isfile(cc):
        print('SKIP（cc 缺失: %s）' % cc)
        return 0
    td = tempfile.mkdtemp(prefix='scd_')
    bad = skip = 0

    if not os.path.isfile(REPRO):
        print('SKIP 最小复现缺失')
        skip += 1
    else:
        for tag, ir in (('lg', False), ('ir', True)):
            obj = os.path.join(td, 'sc_' + tag + '.o')
            r = run(cc, [REPRO, '-c', '-o', obj], ir)
            if r.returncode:
                print('FAIL 最小复现 COMPILE %s=%d' % (tag, r.returncode))
                bad += 1
        if bad == 0:
            ok = h(os.path.join(td, 'sc_lg.o')) == h(os.path.join(td, 'sc_ir.o'))
            if not ok:
                bad += 1
            print('%-4s _t/struct_copy_deref4.c  .o' % ('PASS' if ok else 'FAIL'))
        for tag, ir in (('lg', False), ('ir', True)):
            exe = os.path.join(td, 'sc_' + tag + '.exe')
            r = run(cc, [REPRO, '-o', exe], ir)
            if r.returncode:
                print('FAIL 最小复现 BUILD-EXE %s=%d' % (tag, r.returncode))
                bad += 1
                continue
            rr = subprocess.run([exe], capture_output=True)
            ok = rr.returncode == 0
            if not ok:
                bad += 1
            print('%-4s _t/struct_copy_deref4.c  RUN %s rc=%d' % ('PASS' if ok else 'FAIL', tag, rr.returncode))

    for rel in ('refs.c', 'list-objects.c'):
        src = os.path.join(GIT, rel)
        if not os.path.isfile(src):
            print('SKIP %-28s（语料缺失）' % rel)
            skip += 1
            continue
        lo, iob = os.path.join(td, 'l.o'), os.path.join(td, 'i.o')
        r1 = run(cc, [src, '-c', '-o', lo] + FLAGS_GIT, False)
        r2 = run(cc, [src, '-c', '-o', iob] + FLAGS_GIT, True)
        if r1.returncode or r2.returncode:
            print('FAIL %-28s COMPILE lg=%d ir=%d' % (rel, r1.returncode, r2.returncode))
            bad += 1
            continue
        ok = h(lo) == h(iob)
        if not ok:
            bad += 1
        print('%-4s %-28s 整 .o' % ('PASS' if ok else 'FAIL', rel))

    print('判据结果: %s（失败 %d，跳过 %d）' % ('PASS' if bad == 0 else 'FAIL', bad, skip))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
