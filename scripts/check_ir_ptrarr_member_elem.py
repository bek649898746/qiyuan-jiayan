# -*- coding: utf-8 -*-
"""判据：结构体「指针数组成员」`T *v[N]` 的**元素宽与地址口径**（刀2291 + 刀2295）。

病灶（`T *v[N]`，N 个指针的数组字段）：
  · legacy 嵌套基下标写 `s.v[i] = p`：`正分 = 字段指元素` 取到 **pointee** 宽（`const char *x[4]` 得 1）
    ⟹ 长卯=1 ⟹ 无步长 + 1 字节存 ⟹ 指针截断（真错码；_t/t7.c/_t/t10.c 崩或读垃圾）。
  · IR 态3 回放：同一成员基在「数组字段」登记时 `免解[]=1`（数组退化=地址口径），但回放期该槽
    被兄弟/父上下文重写 ⟹ 退回载值（`movzx`/`mov`），legacy 是 `lea` ⟹ 双后端分叉。
    修法 = 登记期快照 `免解快[]`（节点属性，不可被发射上下文清掉）。

判据三关：
  1. `_t/t11.c`（const char* 数组，变量索引写 + 读）双后端 .o 整文件一致，
     且两产物运行输出 == gcc 金标准（`0:aa|1:bbb|2:cccc|3:ddddd`）；
  2. ffmpeg `libavfilter/vf_identity.c` 双后端 .o 整文件一致（真实语料；同族 vf_psnr/vf_ssim/
     vf_colorlevels 由单套扫描守 + 台账）；
  3. 基线反证：`--cc qcc_zh_seed.exe` 应红（构建时 `qcc_zh_seed.exe` 若已被同步则改用手头旧 exe）。

注：元素**值类别**（`double *v[3]` 的写浮点化 / `*v[i]` 读不装载指针）属另一族，已单列台账
`PTRARR-MEMBER-PTR-VALUE-CATEGORY`，复现 `_t/t12.c` / `_t/t13.c` / `_t/t15.c` / `_t/t16.c`，
不在本判据内（修复时会改 `float *arr[]` 的 legacy 产物，需 IR 同步跟随）。
"""
from qcc_codegen import ENV_VAR as _QCGEN
import argparse
import hashlib
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FF = ['-I', r'D:\qiyuan_home\corpus\ffmpeg_compat.h', '-D', '_WIN32=1',
      '-D', 'HAVE_AV_CONFIG_H=1']
FFROOT = r'D:\qiyuan_home\corpus\FFmpeg-n6.1.1'
EXPECT = {
    't11': '0:aa|1:bbb|2:cccc|3:ddddd',
}


def run(cc, env, args):
    return subprocess.run([cc] + args, capture_output=True, env=env)


def norm(b):
    return b.decode('utf-8', 'replace').replace('\r\n', '\n').replace('\r', '\n').strip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(ROOT, 'qcc_zh_v2.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(ROOT, a.cc)
    if not os.path.exists(cc):
        print('[环境] 找不到编译器: %s' % cc)
        return 2
    out = os.path.join(ROOT, '_t', '_crit_ptrarr_elem')
    os.makedirs(out, exist_ok=True)
    base = dict(os.environ)
    base[_QCGEN] = 'legacy'
    base['QCC_RT_PATH'] = os.path.join(ROOT, 'srclib', 'qcc_rt.c')
    for k in [k for k in base if k.startswith('QCC_DBG') or k == 'QCC_DUMP']:
        base.pop(k, None)
    ir = dict(base)
    ir[_QCGEN] = 'ir'
    bad = 0

    for name in ('t11',):
        src = os.path.join(ROOT, '_t', name + '.c')
        if not os.path.exists(src):
            print('[环境] 找不到复现 %s' % src)
            return 2
        lo = os.path.join(out, name + '.l.o')
        io_ = os.path.join(out, name + '.i.o')
        r1 = run(cc, base, [src, '-c', '-o', lo])
        r2 = run(cc, ir, [src, '-c', '-o', io_])
        if r1.returncode or r2.returncode:
            print('[FAIL] %s 编译失败 rc=%d/%d' % (name, r1.returncode, r2.returncode))
            print(r1.stderr.decode('utf-8', 'replace')[-800:])
            print(r2.stderr.decode('utf-8', 'replace')[-800:])
            return 1
        b1, b2 = open(lo, 'rb').read(), open(io_, 'rb').read()
        if b1 != b2:
            print('[FAIL] %s .o 不一致 legacy %d B (%s) / IR %d B (%s)' % (
                name, len(b1), hashlib.sha256(b1).hexdigest()[:8],
                len(b2), hashlib.sha256(b2).hexdigest()[:8]))
            bad = 1
            continue
        print('[PASS] %s .o 整文件一致 (%d B, %s)' % (
            name, len(b1), hashlib.sha256(b1).hexdigest()[:8]))
        el = os.path.join(out, name + '.l.exe')
        ei = os.path.join(out, name + '.i.exe')
        r3 = run(cc, base, [src, '-o', el])
        r4 = run(cc, ir, [src, '-o', ei])
        if r3.returncode or r4.returncode:
            print('[FAIL] %s 可执行构建失败 rc=%d/%d' % (name, r3.returncode, r4.returncode))
            return 1
        o1 = norm(subprocess.run([el], capture_output=True).stdout)
        o2 = norm(subprocess.run([ei], capture_output=True).stdout)
        if o1 != EXPECT[name] or o2 != EXPECT[name]:
            print('[FAIL] %s 运行 legacy=%r IR=%r（应为 %r）' % (name, o1, o2, EXPECT[name]))
            bad = 1
        else:
            print('[PASS] %s 运行 legacy == IR == gcc（%r）' % (name, o1))

    fsrc = os.path.join(FFROOT, 'libavfilter', 'vf_identity.c')
    if os.path.exists(fsrc):
        lo = os.path.join(out, 'vf_identity.l.o')
        io_ = os.path.join(out, 'vf_identity.i.o')
        r1 = run(cc, base, [fsrc, '-c', '-o', lo] + FF)
        r2 = run(cc, ir, [fsrc, '-c', '-o', io_] + FF)
        if r1.returncode or r2.returncode:
            print('[FAIL] vf_identity.c 编译失败 rc=%d/%d' % (r1.returncode, r2.returncode))
            return 1
        b1, b2 = open(lo, 'rb').read(), open(io_, 'rb').read()
        if b1 != b2:
            print('[FAIL] vf_identity.c .o 不一致 legacy %d B (%s) / IR %d B (%s)' % (
                len(b1), hashlib.sha256(b1).hexdigest()[:8],
                len(b2), hashlib.sha256(b2).hexdigest()[:8]))
            bad = 1
        else:
            print('[PASS] vf_identity.c .o 整文件一致 (%d B, %s)' % (
                len(b1), hashlib.sha256(b1).hexdigest()[:8]))
    else:
        print('[跳过] 找不到 ffmpeg 语料根 %s' % FFROOT)
    return bad


if __name__ == '__main__':
    sys.exit(main())
