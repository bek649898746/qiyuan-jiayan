# -*- coding: utf-8 -*-
"""刀2153 「同名 static 兄弟块的元素宽按声明位置取」回归判据。

病灶（ffmpeg yuv4mpegdec.c `yuv4_read_header`）：
    同一函数两个兄弟块各有一个 `static const struct {...} pix_fmt_array[]`
    （case 'C' 3 字段 = 20 字节；case 'X' 2 字段 = 16 字节）。
    原静态数组路径「按名从前往后取第一个条目」+ IR 登记处「栈偏移当索引」⟹
    两处引用都按 20 缩放（legacy `mov $0x14` / IR 快照 16，176 处）。
修法：
    ① 变量表新增 `变量声明节[]`（`新条目名` 记录声明时刻 AST 节点号）；
    ② legacy 静态数组读/写路径取「声明节点 <= 引用节点」中**最近声明**的条目；
    ③ IR 登记（`素13`）同源；数组名不再让 `指元素[]` 抢先（数组元素宽以变量表为准）。

判据：
  · `_t/ss1.c` 最小复现两路整 `.o` 相同（核心锚）；
  · `libavformat/yuv4mpegdec.c` 两路整 `.o` 相同（本刀目标）；
  · 守卫：af_astats.c / apetag.c / avio.c / tee.c 保持 SAME。

用法：python scripts/check_ir_static_shadow.py [--cc qcc_zh_v2.exe]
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
    (os.path.join(REPO, '_t', 'ss1.c'), [], '核心锚 ss1.c（同名 static 20/16）'),
    ('libavformat/yuv4mpegdec.c', FLAGS_FF, '核心锚 yuv4mpegdec.c'),
    ('libavfilter/af_astats.c', FLAGS_FF, '守卫 af_astats.c'),
    ('libavformat/apetag.c', FLAGS_FF, '守卫 apetag.c'),
    ('libavformat/avio.c', FLAGS_FF, '守卫 avio.c'),
    ('libavformat/tee.c', FLAGS_FF, '守卫 tee.c'),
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
    td = tempfile.mkdtemp(prefix='sshadow_')
    bad = skip = 0

    for rel, flags, label in CASES:
        src = rel if os.path.isabs(rel) else os.path.join(FF, rel)
        if not os.path.isfile(src):
            print('SKIP %-34s（语料缺失）' % label)
            skip += 1
            continue
        lo = os.path.join(td, 'l.o')
        iob = os.path.join(td, 'i.o')
        r1 = run(cc, [src, '-c', '-o', lo] + flags, False)
        r2 = run(cc, [src, '-c', '-o', iob] + flags, True)
        if r1.returncode or r2.returncode:
            print('FAIL %-34s COMPILE lg=%d ir=%d' % (label, r1.returncode, r2.returncode))
            bad += 1
            continue
        ok = h(lo) == h(iob)
        if not ok:
            bad += 1
        print('%-4s %-34s 整 .o  %s/%s' % ('PASS' if ok else 'FAIL', label,
                                            h(lo)[:8], h(iob)[:8]))

    print('判据结果: %s（失败 %d，跳过 %d）' % ('PASS' if bad == 0 else 'FAIL', bad, skip))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
