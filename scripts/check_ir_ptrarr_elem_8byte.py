# -*- coding: utf-8 -*-
"""判据：成员一维指针数组的**元素是指针 8B**（刀2297/2297b）—— 读与写都不得按 pointee 尺寸。

病灶（legacy 真错码，gcc 金标准）：
  `struct FS { int v; char pad[104]; }; struct PS { ...; struct FS *b[4]; };`
  `p[1].b[k] = &fs;` / `p[1].b[k] == &fs`：
    · 写：态11 嵌套基 store 的 逆柒 被 上薄（= 主挂，sizeof(FS)=108）覆盖 ⟹ 108 字节整块拷贝，
      源取「值引用槽地址」；legacy 与 IR 一致地错（SAME-but-wrong）。
    · 读：计进 = 上薄[中系-1] = 108 ⟹ 无载入分支（值 = 地址）⟹ `b[k] == &fs` 恒 0。
  修法：基是「成员/箭头 + 一维指针数组字段（末凶一 && 字段是否指 && 域行数[1]==0）」时：
    写 `逆柒` 不取 上薄（用 长卯=8）；读 `毛简一/计进` 不取 上薄（=8）。
  该判据对 **pointee 类型无关**（结构体指针数组与 double/float 指针数组同规则）；
  再下一维（`b[k]->v`）仍按字段元数据。

判据三关：
  1. `_t/t25.c` 双后端 `.o` 整文件一致，且两产物运行 == gcc（`1 1`）；
  2. 回归守门：`_t/t11.c`（2291 指针数组成员元素宽）、`_t/t23.c`/`_t/t24.c`（2294 两级读）双后端一致且运行 == gcc；
  3. 真实语料 `vf_geq.c` / `vf_fftdnoiz.c` / `avf_showspatial.c` 双后端 `.o` 整文件一致（2294 的反向守门不变）。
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
    out = os.path.join(ROOT, '_t', '_crit_ptrarr_elem8')
    os.makedirs(out, exist_ok=True)
    base = dict(os.environ)
    base[_QCGEN] = 'legacy'
    base['QCC_RT_PATH'] = os.path.join(ROOT, 'srclib', 'qcc_rt.c')
    for k in [k for k in base if k.startswith('QCC_DBG') or k == 'QCC_DUMP']:
        base.pop(k, None)
    ir = dict(base)
    ir[_QCGEN] = 'ir'
    bad = 0

    def dual(name, expect=None):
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

    if dual('t25', EXPECT['t25']) == 2:
        return 2
    dual('t11')
    if dual('t23', EXPECT['t23']) == 2:
        return 2
    dual('t24', EXPECT['t24'])

    for fn in ('vf_geq.c', 'vf_fftdnoiz.c', 'avf_showspatial.c'):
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
