# -*- coding: utf-8 -*-
"""判据：值槽级 整转浮 位宽（刀2300）。

病灶：一个值引用（`源 >= 值基`）被浮点上下文提升时，legacy 的位宽由
`变量是否长` 决定（`码生成浮(变量)`），IR 却在多处按 `值表宽 >= 8` **重算**
⟹ `void *ptr`（宽 8 / 非「长」）被抬成 64 位：
  · ffmpeg `libavfilter/f_drawgraph.c` filter_frame `s->values[i] = ptr` 首差
    `cvtsi2sd eax`（legacy） vs `rax`（IR）；
  · 反向：`float` 目标 ← `long long` 二元（`vf_normalize.c`）时 legacy 发
    `cvtsi2sd rax`，IR 的态22 恒发 32 位。
修法（结构性，不按文件特判）：
  · 新增值槽级决策快照 `值转浮长[值总容]`（2 = 64 位 / 1 = 32 位），由
    `码生成浮(变量)` 的两个位宽分支在 legacy 决策点落表；
  · IR 的 态33 / 浮点实参 / 帧目标浮存 / 态22 源转换一律先读快照，快照缺省才
    回退旧的 `值表宽 >= 8` / `转浮长[]` 判据。

判据：
  1. `libavfilter/f_drawgraph.c` 双后端 `.o` 整文件一致（修前 DIFF）；
  2. `_t/t27.c`（值槽整转浮两类形态）双后端 `.o` 一致且运行输出一致；
  3. 回归守门：vf_signature/signature_lookup/vf_geq/vf_fftdnoiz/avf_showspatial/
     vf_curves/vf_lut3d/vf_tmidequalizer 整文件一致。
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
    out = os.path.join(ROOT, '_t', '_crit_valueref_cvt')
    os.makedirs(out, exist_ok=True)
    base = dict(os.environ)
    base[_QCGEN] = 'legacy'
    base['QCC_RT_PATH'] = os.path.join(ROOT, 'srclib', 'qcc_rt.c')
    for k in [k for k in base if k.startswith('QCC_DBG') or k == 'QCC_DUMP']:
        base.pop(k, None)
    ir = dict(base)
    ir[_QCGEN] = 'ir'
    bad = 0

    def dual_local(name, run_check=False):
        nonlocal bad
        src = os.path.join(ROOT, '_t', name + '.c')
        if not os.path.exists(src):
            print('[环境] 找不到复现: %s' % src)
            return 2
        lo = os.path.join(out, name + '.l.o')
        io_ = os.path.join(out, name + '.i.o')
        r1 = subprocess.run([cc, src, '-c', '-o', lo], capture_output=True, env=base)
        r2 = subprocess.run([cc, src, '-c', '-o', io_], capture_output=True, env=ir)
        if r1.returncode or r2.returncode:
            print('[FAIL] %s 编译失败 rc=%d/%d' % (name, r1.returncode, r2.returncode))
            print((r1.stderr + r2.stderr).decode('utf-8', 'replace')[-800:])
            bad = 1
            return 1
        b1, b2 = open(lo, 'rb').read(), open(io_, 'rb').read()
        if b1 != b2:
            print('[FAIL] %s .o 不一致 legacy %d B (%s) / IR %d B (%s)' % (
                name, len(b1), hashlib.sha256(b1).hexdigest()[:8],
                len(b2), hashlib.sha256(b2).hexdigest()[:8]))
            bad = 1
        else:
            print('[PASS] %s .o 整文件一致 (%d B, %s)' % (
                name, len(b1), hashlib.sha256(b1).hexdigest()[:8]))
        if run_check:
            el = os.path.join(out, name + '.l.exe')
            ei = os.path.join(out, name + '.i.exe')
            r3 = subprocess.run([cc, src, '-o', el], capture_output=True, env=base)
            r4 = subprocess.run([cc, src, '-o', ei], capture_output=True, env=ir)
            if r3.returncode or r4.returncode:
                print('[FAIL] %s 可执行构建失败 rc=%d/%d' % (name, r3.returncode, r4.returncode))
                bad = 1
                return 1
            o1 = norm(subprocess.run([el], capture_output=True).stdout)
            o2 = norm(subprocess.run([ei], capture_output=True).stdout)
            if o1 != o2:
                print('[FAIL] %s 运行 legacy=%r IR=%r' % (name, o1, o2))
                bad = 1
            else:
                print('[PASS] %s 运行 legacy == IR（%r）' % (name, o1))
        return 0

    if dual_local('t27', run_check=True) == 2:
        return 2

    files = ('f_drawgraph.c', 'vf_signature.c', 'signature_lookup.c', 'vf_geq.c',
             'vf_fftdnoiz.c', 'avf_showspatial.c', 'vf_curves.c', 'vf_lut3d.c',
             'vf_tmidequalizer.c')
    for fn in files:
        fsrc = os.path.join(FFROOT, 'libavfilter', fn)
        if not os.path.exists(fsrc):
            print('[跳过] 找不到 ffmpeg 语料根 %s' % FFROOT)
            break
        flo = os.path.join(out, fn + '.l.o')
        fio = os.path.join(out, fn + '.i.o')
        r1 = subprocess.run([cc, fsrc, '-c', '-o', flo] + FF, capture_output=True, env=base)
        r2 = subprocess.run([cc, fsrc, '-c', '-o', fio] + FF, capture_output=True, env=ir)
        if r1.returncode or r2.returncode:
            print('[FAIL] %s 编译失败 rc=%d/%d' % (fn, r1.returncode, r2.returncode))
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
