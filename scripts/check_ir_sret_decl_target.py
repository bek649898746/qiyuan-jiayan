# -*- coding: utf-8 -*-
"""判据：sret 声明回放恢复 legacy 的 sret 目标（刀2298）。

病灶：`MatchingInfo` 按值返回（>8B）的调用在 **目标变量赋值** 语境（`bestmatch = evaluate_parameters(...)`）：
  · legacy 把目标变量槽当 sret 缓冲（`lea rcx,[rbp-0x1160]`，调用点只减 shadow 0x30）；
  · IR 的 `抽存` 在 `调声标` 分支只 `IR发节点(源)`，未恢复 `码生成结构返偏移`
    ⟹ 该调用因 `调属[]` 为空落「重跑 legacy」兜底，重跑时无 sret 目标 ⟹ legacy 走
    「丢弃 sret 临时」支（多一次 `sub rsp,0x38`、rcx 指向 -0x17100）。
修法：`调声标` 分支在重放前写回登记期快照 `调构偏[源]/调构态[源]`，调用后恢复。

判据：
  1. ffmpeg `libavfilter/signature_lookup.c` 双后端 `.o` 整文件一致（本刀直接收益）；
  2. 回归守门：`_t/t25.c`（2297 指针数组元素）、`_t/t23.c`/`_t/t24.c`（2294 两级读）双后端一致且运行 == gcc；
     `vf_geq.c` / `vf_fftdnoiz.c` / `avf_showspatial.c` 整文件一致。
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
EXPECT = {'t25': '1 1', 't23': '450 600 750', 't24': '450 600 750'}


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
    out = os.path.join(ROOT, '_t', '_crit_sret_decl')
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

    if dual_local('t25', EXPECT['t25']) == 2:
        return 2
    if dual_local('t23', EXPECT['t23']) == 2:
        return 2
    dual_local('t24', EXPECT['t24'])

    for fn in ('signature_lookup.c', 'vf_geq.c', 'vf_fftdnoiz.c', 'avf_showspatial.c'):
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
