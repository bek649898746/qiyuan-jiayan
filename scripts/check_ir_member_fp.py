# -*- coding: utf-8 -*-
"""「成员读 × 双精度消费」的整段捕获 —— 回归判据（刀2057）。

病灶：`(double)arr[j].int_field` 时 legacy 的 `码生成浮` 发「推测性双载」
（地址链 ×2 + `movsd` + `mov` + `cvtsi2sd`），而 IR 的态 27 载入分支只发 `mov` + `cvtsi2sd`
⟹ 少 74 字节（libjpeg `tjexample.c`）。修法：`浮捕=2` 扩到「态 27 + 现高==10」（走整段捕获回放），
并把 `整转浮` 的源宽按 `域宽表` 分流（int 字段用 `%eax`，不是硬编码的 64 位源）。

判据：两路 `-c` 的 `.text` 必须相同。
  1) 内置最小复现（静态结构体数组 + 下标 + 成员 + double 转型）
  2) 若语料 `tjexample.c` 存在，同时校验

用法：python scripts/check_ir_member_fp.py [--cc qcc_zh_v2.exe]
"""
from qcc_codegen import ENV_VAR as _QCGEN
import argparse
import os
import struct
import subprocess
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIBJPEG = r'D:\qiyuan_home\corpus\libjpeg-turbo-3.0.3'

MINI = r'''typedef unsigned long size_t;
typedef struct { int num, denom; } tjscalingfactor;
static const tjscalingfactor scalingFactors[] = {
  { 1, 1 }, { 2, 1 }, { 1, 2 }, { 3, 2 }, { 1, 4 }, { 3, 4 }
};
#define NUMSF (sizeof(scalingFactors) / sizeof(scalingFactors[0]))
int pick(double target)
{
  int j;
  for (j = 0; j < (int)NUMSF; j++) {
    double v = (double)scalingFactors[j].num / (double)scalingFactors[j].denom;
    if ((double)target == v) return j;
  }
  return -1;
}
int main(void)
{
  int t = scalingFactors[0].num;
  return pick(t);
}
'''


def text_of(p):
    d = open(p, 'rb').read()
    if len(d) < 20:
        return None
    nsec = struct.unpack_from('<H', d, 2)[0]
    optsz = struct.unpack_from('<H', d, 16)[0]
    off = 20 + optsz
    for i in range(nsec):
        b = off + i * 40
        if d[b:b+8].rstrip(b'\x00') == b'.text':
            rawsz, rawptr = struct.unpack_from('<II', d, b + 16)
            return d[rawptr:rawptr+rawsz]
    return None


def two_way(cc, src, flags, td, tag):
    lo, io_ = os.path.join(td, tag + '_l.o'), os.path.join(td, tag + '_i.o')
    env = dict(os.environ)
    env[_QCGEN] = 'legacy'
    r1 = subprocess.run([cc, src, '-c', '-o', lo] + flags, capture_output=True, env=env)
    env[_QCGEN] = 'ir'
    r2 = subprocess.run([cc, src, '-c', '-o', io_] + flags, capture_output=True, env=env)
    if r1.returncode != 0 or r2.returncode != 0:
        msg = (r1.stderr + r2.stderr).decode('gbk', 'replace')
        return False, 'COMPILE FAIL lg=%d ir=%d %s' % (r1.returncode, r2.returncode, msg.strip()[:160])
    a, b = text_of(lo), text_of(io_)
    if a is None or b is None:
        return False, 'NO .text'
    if a == b:
        return True, 'SAME .text=%d' % len(a)
    f = next((i for i in range(min(len(a), len(b))) if a[i] != b[i]), min(len(a), len(b)))
    return False, 'DIFF LG=%d IR=%d delta=%+d first=%d' % (len(a), len(b), len(b) - len(a), f)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(REPO, 'qcc_zh_v2.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(REPO, a.cc)
    if not os.path.isfile(cc):
        print('MISSING cc: %s' % cc)
        return 1
    td = tempfile.mkdtemp(prefix='ir_member_fp_')
    fails = 0

    mini = os.path.join(td, 'mini.c')
    open(mini, 'w', encoding='utf-8').write(MINI)
    ok, msg = two_way(cc, mini, [], td, 'mini')
    print('[%s] 最小复现 (double)arr[j].int_field: %s' % ('PASS' if ok else 'FAIL', msg))
    if not ok:
        fails += 1

    real = os.path.join(LIBJPEG, 'tjexample.c')
    if os.path.isfile(real):
        ok, msg = two_way(cc, real, ['-I', LIBJPEG], td, 'tjexample')
        print('[%s] 语料 libjpeg/tjexample.c: %s' % ('PASS' if ok else 'FAIL', msg))
        if not ok:
            fails += 1
    else:
        print('[SKIP] 语料 tjexample.c 不存在')

    print('=== check_ir_member_fp: %s ===' % ('PASS' if fails == 0 else 'FAIL(%d)' % fails))
    return 0 if fails == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
