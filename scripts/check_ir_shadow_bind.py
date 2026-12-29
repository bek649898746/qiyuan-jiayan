# -*- coding: utf-8 -*-
"""刀2140 「同名局部遮蔽：值源位误取外层槽」回归判据。

病灶（ffmpeg `libavformat/apetag.c` `ape_tag_read_field`）：
    `int ret = ff_add_attached_pic(...)` 在内层 if 块中声明，与外层 `int ret;` 同名遮蔽。
    `返回 ret;` 的 IR 接管先调 `值源位(子0)`；此时 `覆盖序F/覆盖名F`（覆盖快照）
    还是**父节点**（返回节点，`节绑=-1`）⟹ `绑定条目` 落空 ⟹ `查活变量("ret")`
    命中**外层**槽 ⟹ `mov eax,[rbp-0x111c]`（legacy 是内层 `-0x113c`）—— 真错码。
同类：git `builtin/difftool.c`（挂账 IR-SHADOW-SLOT，帧槽 −0x1230 vs −0x1610）。

修法（刀2140）：`值源位` / `值节点引用` 在 IR 后端下优先使用 `节绑[节]`
（该变量节点自己的解析期绑定快照），legacy 路径不变。

判据（真实语料，逐字节）：
  · `libavformat/apetag.c` 整 `.o` 相同（核心锚，修前必红：bbf511803? 见证据）；
  · `git/builtin/difftool.c` 整 `.o` 相同（同族收益）；
  · 守卫：`libavformat/aacdec.c`、`libavformat/ac3dec.c`、`git/refs.c`、`git/list-objects.c`
    （无遮蔽情形，不得倒退）。

用法：python scripts/check_ir_shadow_bind.py [--cc qcc_zh_v2.exe]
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

CASES = [
    ('ff', os.path.join('libavformat', 'apetag.c'), '核心锚 apetag.c', FLAGS_FF),
    ('git', os.path.join('builtin', 'difftool.c'), '同族 difftool.c', FLAGS_GIT),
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
    rt = os.path.join(REPO, 'srclib', 'qcc_rt.c')
    if os.path.exists(rt):
        e['QCC_RT_PATH'] = rt      # 与 scripts/check_ir_*.py 同口径（运行时助手注入一致）
    return subprocess.run([cc] + args, capture_output=True, env=e)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(REPO, 'qcc_zh_v2.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(REPO, a.cc)
    if not os.path.isfile(cc):
        print('SKIP（cc 缺失: %s）' % cc)
        return 0
    td = tempfile.mkdtemp(prefix='shb_')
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
