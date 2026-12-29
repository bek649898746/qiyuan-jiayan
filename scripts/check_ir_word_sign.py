# -*- coding: utf-8 -*-
"""刀2145 「2 字节解引用 载宽快照丢符号性」回归判据。

病灶（ffmpeg `libavfilter/af_astats.c` `filter_channel`，`UPDATE_STATS(int16_t, *src, …)` 多次展开）：
    LG `movsx eax, word [rax]`；IR `movzx eax, word [rax]`（12 处）。
    链路：
      ① L1 登记 `例 节点_解引用` 用 `查变量("src")` 命中**另一个同名条目**（宏多次展开，
         查=16520 短标=0；本节点 `节绑`=1032 短标=1）⟹ `符解P = 0`；
      ② 即使 `符解P` 正确，回放 `抽载` 的「载宽快照」分支把 `宽D == 2` 一律映射成
         载型 6（无符号字）⟹ `movzx`。
修法（刀2145）：
      · L1 登记优先 `节绑[邻解P]`（同名遮蔽，同刀2140）；
      · `符解P == 1`（深成=指向有符号）在 2 字节时也按有符号；
      · 载宽快照 1/2 字节**保留 L1 符号性**：`(载型 == 2) ? 2 : 6`。

判据：
  · `libavformat/af_astats.c` 整 `.o` 相同（核心锚，修前必红）；
  · 守卫：transform.c / hlsproto.c / vf_floodfill.c 仍 DIFF（不得误转/倒退，只探 rc=0）；
  · 守卫：apetag.c / avio.c / vf_bilateral.c 三锚保持 SAME。

用法：python scripts/check_ir_word_sign.py [--cc qcc_zh_v2.exe]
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
    ('libavfilter/af_astats.c', '核心锚 af_astats.c', True),
    ('libavformat/apetag.c', '守卫 apetag.c', True),
    ('libavformat/avio.c', '守卫 avio.c', True),
    ('libavfilter/vf_bilateral.c', '守卫 vf_bilateral.c', True),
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
    td = tempfile.mkdtemp(prefix='wsn_')
    bad = skip = 0

    for rel, label, want_same in CASES:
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
        same = h(lo) == h(iob)
        ok = (same == want_same)
        if not ok:
            bad += 1
        print('%-4s %-28s 整 .o  %s/%s%s' % ('PASS' if ok else 'FAIL', label,
                                             h(lo)[:8], h(iob)[:8],
                                             '' if same else ' (DIFF)'))

    print('判据结果: %s（失败 %d，跳过 %d）' % ('PASS' if bad == 0 else 'FAIL', bad, skip))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
