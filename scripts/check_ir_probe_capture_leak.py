# -*- coding: utf-8 -*-
"""刀2139 「捕获段内静默探测泄漏」回归判据。

病灶：ffmpeg `libavformat/avio.c` `ffurl_seek2`：
    ret = h->prot->url_seek(h, pos, whence & ~AVSEEK_FORCE);
IR 比 legacy 多一组 `mov eax,0x20000; not eax`（ffurl_seek2 67 vs 69 条指令）。

根因（SITE 日志实证）：
    函数指针调用把整段调用连实参求值一起捕获（cap=1）；`节点_十八`(~x) /
    `节点_非节`(!x) 的 IR 接管分支先做静默探测（静默发=1）算宽度，探测结束只回滚
    `码位`、没回滚捕获缓冲写指针 `内建填` ⟹ 探测字节残留在 `内建缓`，
    回放时与真发射各出一份。
SITE 记录：
    cp=43753 sm=1 cap=1 移动 r0,131072 / 按位反 r0     ← 探测（写进捕获缓冲）
    cp=43753 sm=0 cap=1 移动 r0,131072 / 按位反 r0     ← 真发射（再写一次）
    ⟹ 产物两组。

修法（刀2139）：探测期间 `内捕深` 临时置 0（保存/恢复）——「探测不是捕获」。

判据（真实语料，逐字节）：
  · `libavformat/avio.c` 整 `.o` 两后端相同（核心锚，修前必红）；
  · 守卫 1：`libavformat/aacdec.c`、`libavformat/ac3dec.c`（基线 SAME，不得倒退）；
  · 守卫 2：git `refs.c`、`list-objects.c`（基线 SAME，不得倒退）。

用法：python scripts/check_ir_probe_capture_leak.py [--cc qcc_zh_v2.exe]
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
GIT = os.environ.get('GIT_SRC') or r'C:\Users\Administrator\Desktop\git-2.45.2'
FLAGS_GIT = ['-I', os.path.join(REPO, 'compat_prelude.h'), '-I', os.path.join(GIT, 'compat', 'regex'),
             '-I', GIT, '-D', '__STDC_VERSION__=199901L', '-D', '__GNUC__=5',
             '-D', '_WIN32=1', '-D', 'REG_STARTEND=1']

# (套, 相对路径, 标签, flags)
CASES = [
    ('ff', os.path.join('libavformat', 'avio.c'), '核心锚 avio.c', FLAGS_FF),
    ('ff', os.path.join('libavformat', 'aacdec.c'), '守卫 aacdec.c', FLAGS_FF),
    ('ff', os.path.join('libavformat', 'ac3dec.c'), '守卫 ac3dec.c', FLAGS_FF),
    ('git', 'refs.c', '守卫 git/refs.c', FLAGS_GIT),
    ('git', 'list-objects.c', '守卫 git/list-objects.c', FLAGS_GIT),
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
    return subprocess.run([cc] + args, capture_output=True, env=e)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(REPO, 'qcc_zh_v2.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(REPO, a.cc)
    if not os.path.isfile(cc):
        print('SKIP（cc 缺失: %s）' % cc)
        return 0
    td = tempfile.mkdtemp(prefix='pcl_')
    bad = skip = 0

    for kind, rel, label, flags in CASES:
        root = FF if kind == 'ff' else GIT
        src = os.path.join(root, rel)
        if not os.path.isfile(src):
            print('SKIP %-28s（语料缺失: %s）' % (label, src))
            skip += 1
            continue
        lo = os.path.join(td, 'l.o')
        iob = os.path.join(td, 'i.o')
        r1 = run(cc, [src, '-c', '-o', lo] + flags, False)
        r2 = run(cc, [src, '-c', '-o', iob] + flags, True)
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
