# -*- coding: utf-8 -*-
"""判据：双指针字段作数组基写 `p->field[j] = v` 的取值载（当前红）。

用法: python scripts/check_ptrfield_array_store.py [--cc qcc_zh_v2.exe]

病灶（2026-12-13 刀2273 侦察时发现，两后端同形，legacy 侧真错码）：
  `_t/ptrfield_arr.c`: `rs.remotes[0]->pushurl[2] = "X";`
  生成的存目标序列（legacy，IR 逐字复刻）：

      add rax, i*8          ; &remotes[i]
      mov rax, [rax]        ; remotes[i]
      add rax, 0x38         ; &pushurl
      mov rax, [rax]        ; pushurl            <- 正确的一次
      pop r11               ; j
      mov rax, [rax]        ; pushurl[0]         <- **多余**：把首元素当数组基
      imul j, 8; add
      mov [rax], rbx

  `码生成内存指` 在该分支载值后未清，外层存模板再解一次引用。
  运行期写入 `pushurl[0] + j*8`（本复现 pushurl[0]==NULL ⟹ 0xC0000005）；
  gcc 输出 `X X X`。

通过条件（修复后）：
  ① 两模式可执行文件输出均为 `X X X`（不再崩溃）；
  ② 两模式整 .o 字节相同（修 legacy 时 IR 必须同步）。
"""
from qcc_codegen import ENV_VAR as _QCGEN
import argparse
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, '_t', 'ptrfield_arr.c')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(ROOT, 'qcc_zh_v2.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(ROOT, a.cc)
    if not os.path.exists(cc):
        print('[环境] 找不到编译器: %s' % cc)
        return 2
    out = os.path.join(ROOT, '_t', '_crit_ptrfield_arr')
    os.makedirs(out, exist_ok=True)
    base = dict(os.environ)
    base[_QCGEN] = 'legacy'
    base['QCC_RT_PATH'] = os.path.join(ROOT, 'srclib', 'qcc_rt.c')
    for k in [k for k in base if k.startswith('QCC_DBG') or k == 'QCC_DUMP']:
        base.pop(k, None)
    ir = dict(base)
    ir[_QCGEN] = 'ir'
    rc = 0
    objs = {}
    for tag, env in (('legacy', base), ('ir', ir)):
        obj = os.path.join(out, 'pf_%s.o' % tag)
        exe = os.path.join(out, 'pf_%s.exe' % tag)
        r1 = subprocess.run([cc, SRC, '-c', '-o', obj], capture_output=True, env=env)
        r2 = subprocess.run([cc, SRC, '-o', exe], capture_output=True, env=env)
        if r1.returncode or r2.returncode:
            print('[FAIL] %s 编译失败 rc=%d/%d' % (tag, r1.returncode, r2.returncode))
            rc = 1
            continue
        objs[tag] = open(obj, 'rb').read()
        p = subprocess.run([exe], capture_output=True)
        txt = (p.stdout or b'').decode('ascii', 'replace').strip()
        if p.returncode != 0 or txt != 'X X X':
            print('[FAIL] %s 运行 rc=%d out=%r（期望 0 / X X X；存目标多一次解引用，写到 pushurl[0]+j*8）'
                  % (tag, p.returncode, txt))
            rc = 1
        else:
            print('[PASS] %s 运行 X X X' % tag)
    if len(objs) == 2 and objs['legacy'] != objs['ir']:
        print('[FAIL] 两模式 .o 不一致: legacy %d B / IR %d B'
              % (len(objs['legacy']), len(objs['ir'])))
        rc = 1
    elif len(objs) == 2:
        print('[PASS] 两模式 .o 一致 (%d B)' % len(objs['legacy']))
    return rc


if __name__ == '__main__':
    sys.exit(main())
