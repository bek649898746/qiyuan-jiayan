# -*- coding: utf-8 -*-
"""刀2149 「成员数组基的一维下标用行宽」回归判据。

病灶（ffmpeg `usmdec.c parse_chunk`，`usm->ch[ch_type][stream_index]`，
      `USMDemuxContext { USMChannel ch[4][256]; }`，sizeof(USMChannel)=0x38）：
    LG: mov r9d,0x3800 ; imul   （行步长 256×56 = 14336）
    IR: mov r9d,0x38   ; imul   （元素步长 56）—— 真错码。

根因：`例 节点_下标` 的通用登记 `素13 = 节点指元素(成员)` 返回**元素**；
      而 legacy 的 `逆柒` 对二维成员数组第一维用**行宽**。
      探针 x3 实证：`序七(成员节点)` 返回表达式类型（USMChannel=51），
      宿主构序须取 `序七(基的基)`（=USMDemuxContext）。
修法：基是成员/箭头且 `末凶一`（数组字段）时，
      `素13 = 类型表[宿主].字段[标].域行数[0]`（一维数组该值 = 元素尺寸 ⟹ 无副作用）。

判据：
  · usmdec.c / vf_morpho.c / vf_lut.c / vf_showinfo.c / vf_tmidequalizer.c / img2enc.c
    整 `.o` 相同（本刀 +6 文件）；
  · 守卫：apetag.c / avio.c / af_astats.c / hlsproto.c / vf_bilateral.c 保持 SAME。

用法：python scripts/check_ir_member_arr_row.py [--cc qcc_zh_v2.exe]
"""
from qcc_codegen import ENV_VAR as _QCGEN
import argparse
import hashlib
import os
import subprocess
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FF = os.environ.get('FFMPEG_SRC') or r'D:\qiyuan_home\corpus\FFmpeg-n6.1.1'
FLAGS_FF = ['-I', r'D:\qiyuan_home\corpus\ffmpeg_compat.h',
            '-D', '_WIN32=1', '-D', 'HAVE_AV_CONFIG_H=1']

CASES = [
    ('libavformat/usmdec.c', '核心锚 usmdec.c'),
    ('libavfilter/vf_morpho.c', '核心 vf_morpho.c'),
    ('libavfilter/vf_lut.c', '核心 vf_lut.c'),
    ('libavfilter/vf_showinfo.c', '核心 vf_showinfo.c'),
    ('libavfilter/vf_tmidequalizer.c', '核心 vf_tmidequalizer.c'),
    ('libavformat/img2enc.c', '核心 img2enc.c'),
    ('libavformat/apetag.c', '守卫 apetag.c'),
    ('libavformat/avio.c', '守卫 avio.c'),
    ('libavfilter/af_astats.c', '守卫 af_astats.c'),
    ('libavformat/hlsproto.c', '守卫 hlsproto.c'),
    ('libavfilter/vf_bilateral.c', '守卫 vf_bilateral.c'),
]


def h(p):
    return hashlib.sha256(open(p, 'rb').read()).hexdigest()


def run(cc, args, ir):
    e = dict(os.environ)
    if ir:
        e[_QCGEN] = 'ir'
    else:
        e[_QCGEN] = 'legacy'
    for k in [k for k in e if k.startswith('QCC_DBG') or k == 'QCC_DUMP']:
        e.pop(k, None)
    rt = os.path.join(REPO, 'srclib', 'qcc_rt.c')
    if os.path.exists(rt):
        e['QCC_RT_PATH'] = rt
    return subprocess.run([cc] + args, capture_output=True, env=e)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(REPO, 'qcc_zh_v2.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(REPO, a.cc)
    if not os.path.isfile(cc):
        print('SKIP（cc 缺失: %s）' % cc)
        return 0
    td = tempfile.mkdtemp(prefix='marr_')
    bad = skip = 0

    for rel, label in CASES:
        src = os.path.join(FF, rel)
        if not os.path.isfile(src):
            print('SKIP %-28s（语料缺失）' % label)
            skip += 1
            continue
        lo = os.path.join(td, 'l.o')
        iob = os.path.join(td, 'i.o')
        r1 = run(cc, [src, '-c', '-o', lo] + FLAGS_FF, False)
        r2 = run(cc, [src, '-c', '-o', iob] + FLAGS_FF, True)
        if r1.returncode or r2.returncode:
            print('FAIL %-28s COMPILE lg=%d ir=%d' % (label, r1.returncode, r2.returncode))
            bad += 1
            continue
        ok = h(lo) == h(iob)
        if not ok:
            bad += 1
        print('%-4s %-28s 整 .o  %s/%s' % ('PASS' if ok else 'FAIL', label,
                                            h(lo)[:8], h(iob)[:8]))

    print('判据结果: %s（失败 %d，跳过 %d）' % ('PASS' if bad == 0 else 'FAIL', bad, skip))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
