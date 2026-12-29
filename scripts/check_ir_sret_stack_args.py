# -*- coding: utf-8 -*-
"""判据：sret 调用的栈实参位置（刀2299/2299b/2299c）。

病灶：`T f(...)` 按值返回 >8B 结构体时，隐藏 rcx 占一个寄存器位 ⟹ 可见实参整体右移一档：
  可见 0..2 → rdx/r8/r9；可见 3+ → [rsp+32+8*(k-3)]。
  · legacy 的「真 ABI 重定位」循环（L37598）按**无 sret** 的槽位再写一遍 ⟹ 可见 4 覆盖可见 3
    （vf_signature request_frame `lookup_signatures(ctx,sic,sc,sc2,sic->mode)`：arg4 被写成 mode）；
  · IR 的多实参回放栈循环固定从 4 起 ⟹ 可见 3 从不落栈、可见 4 落进 arg4 槽；
  · legacy 源子栈支用打包指令带出 `mov rax,rax` 空转，IR 直接搬 ⟹ 每栈实参差 3 字节。
修法：legacy 重定位循环加 `!源子` 门；IR `栈起R = sret ? 3 : 4` 且槽位按 `键R-栈起R`；
legacy 源子栈支直接 `移寄存器栈64 + 移栈寄存器64`（去掉恒等空转）。

判据：
  1. `libavfilter/vf_signature.c`、`libavfilter/signature_lookup.c` 双后端 `.o` 整文件一致；
  2. `_t/t26.c`（5 实参 + sret，运行 == gcc）双后端一致；
  3. 回归守门：t25/t23/t24 + vf_geq/vf_fftdnoiz/avf_showspatial。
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
EXPECT = {'t26': '15 45 5 4 3', 't25': '1 1', 't23': '450 600 750', 't24': '450 600 750'}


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
    out = os.path.join(ROOT, '_t', '_crit_sret_stack')
    os.makedirs(out, exist_ok=True)
    base = dict(os.environ)
    base[_QCGEN] = 'legacy'
    base['QCC_RT_PATH'] = os.path.join(ROOT, 'srclib', 'qcc_rt.c')
    for k in [k for k in base if k.startswith('QCC_DBG') or k == 'QCC_DUMP']:
        base.pop(k, None)
    ir = dict(base)
    ir[_QCGEN] = 'ir'
    bad = 0

    def dual_local(name, expect=None):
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
        if expect:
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
            if o1 != expect or o2 != expect:
                print('[FAIL] %s 运行 legacy=%r IR=%r（应为 %r）' % (name, o1, o2, expect))
                bad = 1
            else:
                print('[PASS] %s 运行 legacy == IR == gcc（%r）' % (name, o1))
        return 0

    if dual_local('t26', EXPECT['t26']) == 2:
        return 2
    if dual_local('t25', EXPECT['t25']) == 2:
        return 2
    if dual_local('t23', EXPECT['t23']) == 2:
        return 2
    dual_local('t24', EXPECT['t24'])

    for fn in ('vf_signature.c', 'signature_lookup.c', 'vf_geq.c', 'vf_fftdnoiz.c', 'avf_showspatial.c'):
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
