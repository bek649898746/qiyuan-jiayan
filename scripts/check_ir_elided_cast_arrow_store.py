# -*- coding: utf-8 -*-
"""判据：转型被省略时目标类型标签随箭取重写下移（刀2325）

病灶：`((av_alias32*)(&dst[k*4]))->u32 = lut[s->w - j - 1];`（avf_showvolume filter_frame）
- legacy（修前）：整条赋值**静默丢弃**（循环体只剩后面的 `if (j & step) j += step`，
  运行后 buf 全 0；gcc 金标准每 4 字节写入 lut 值）
- IR：正常写入

根因：`(&X[i])->f = v` 的箭取重写（L~39758）把目标基换成 取址 的操作数（下标），
但 `(T*)` 转型不建节点，`节转序` 目标类型标签落在 取址 节点上（L19475）⟹ 重写后标签
留在被摘掉的取址节点上，`数组[i].字段` 路径按 X 的元素类型查字段 ⟹ 域偏移 -1 ⟹
`数组[i].字段.写.域偏移<0-整段未发射`。修法：重写时把标签一并下移到新基节点。

判据：
  1. `_t/t73.c`（AV_WN32A 形态最小复现）双路 `.o` 一致；
  2. `_t/t73c.c`（五种基形态：直接转型/局部指针/裸解引用转型/`dst+k*4`）双路一致；
  3. `_t/t73b.c` 运行：legacy 与 IR 输出一致，且等于 gcc 金标准；
  4. 真实语料：avf_showvolume（本刀增益）；
  5. 守卫（成员写/捕获跨度族）：vf_floodfill、af_arnndn、avf_showspectrum、avf_avectorscope、
     vf_xfade、af_aiir、vf_blend、vf_curves、vf_lut3d、vf_fftdnoiz；
  6. 跨套守卫：lua lapi / git diff / libpng pngread。
"""
from qcc_codegen import ENV_VAR as _QCGEN
import argparse
import hashlib
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
C = r'D:\qiyuan_home\corpus'
FFROOT = os.path.join(C, 'FFmpeg-n6.1.1')
FF = ['-I', os.path.join(C, 'ffmpeg_compat.h'), '-D', '_WIN32=1', '-D', 'HAVE_AV_CONFIG_H=1']
LUA = os.path.join(C, 'lua-5.4.7')
PNG = os.path.join(C, 'libpng-1.6.43')
PNGF = ['-I', os.path.join(C, 'png_compat.h'), '-I', PNG, '-I', os.path.join(C, 'zlib-1.3.1')]
GIT = r'C:\Users\Administrator\Desktop\git-2.45.2'
GITF = ['-I', os.path.join(ROOT, 'compat_prelude.h'), '-I', os.path.join(GIT, r'compat\regex'),
        '-I', GIT, '-D', '__STDC_VERSION__=199901L', '-D', '__GNUC__=5',
        '-D', '_WIN32=1', '-D', 'REG_STARTEND=1']

TARGETS = [
    ('t73.c', os.path.join(ROOT, '_t', 't73.c'), []),
    ('t73c.c', os.path.join(ROOT, '_t', 't73c.c'), []),
    ('avf_showvolume.c', os.path.join(FFROOT, 'libavfilter', 'avf_showvolume.c'), FF),
    ('vf_floodfill.c', os.path.join(FFROOT, 'libavfilter', 'vf_floodfill.c'), FF),
    ('af_arnndn.c', os.path.join(FFROOT, 'libavfilter', 'af_arnndn.c'), FF),
    ('avf_showspectrum.c', os.path.join(FFROOT, 'libavfilter', 'avf_showspectrum.c'), FF),
    ('avf_avectorscope.c', os.path.join(FFROOT, 'libavfilter', 'avf_avectorscope.c'), FF),
    ('vf_xfade.c', os.path.join(FFROOT, 'libavfilter', 'vf_xfade.c'), FF),
    ('af_aiir.c', os.path.join(FFROOT, 'libavfilter', 'af_aiir.c'), FF),
    ('vf_blend.c', os.path.join(FFROOT, 'libavfilter', 'vf_blend.c'), FF),
    ('vf_curves.c', os.path.join(FFROOT, 'libavfilter', 'vf_curves.c'), FF),
    ('vf_lut3d.c', os.path.join(FFROOT, 'libavfilter', 'vf_lut3d.c'), FF),
    ('vf_fftdnoiz.c', os.path.join(FFROOT, 'libavfilter', 'vf_fftdnoiz.c'), FF),
    ('lapi.c', os.path.join(LUA, 'lapi.c'), ['-I', LUA]),
    ('diff.c', os.path.join(GIT, 'diff.c'), GITF),
    ('pngread.c', os.path.join(PNG, 'pngread.c'), PNGF),
]

GOLD = '88 0 0 0 88 0 0 0 88 0 0 0 88 0 0 0'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(ROOT, 'qcc_zh_v2.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(ROOT, a.cc)
    if not os.path.exists(cc):
        print('[错误] 找不到编译器: %s' % cc)
        return 2
    out = os.path.join(ROOT, '_t', '_crit_elided_cast_arrow')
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
    # 运行判据：转型写必须真落地（修前 legacy 输出全 0）
    src = os.path.join(ROOT, '_t', 't73b.c')
    runs = {}
    for tag, env in (('leg', base), ('ir', ir)):
        exe = os.path.join(out, 't73b_%s.exe' % tag)
        r = subprocess.run([cc, src, '-o', exe], capture_output=True, env=env)
        if r.returncode:
            print('[FAIL] t73b 运行判据 %s 编译失败 rc=%d' % (tag, r.returncode))
            print((r.stderr or b'').decode('utf-8', 'replace')[-400:])
            bad = 1
            continue
        p = subprocess.run([exe], capture_output=True, env=base)
        runs[tag] = p.stdout.decode('utf-8', 'replace').strip()
    if len(runs) == 2:
        ok = runs['leg'] == runs['ir'] == GOLD
        print('%s t73b 运行 legacy=%r IR=%r (金标准 %r)' % (
            '[PASS]' if ok else '[FAIL]', runs['leg'], runs['ir'], GOLD))
        if not ok:
            bad = 1
    return bad


if __name__ == '__main__':
    sys.exit(main())
