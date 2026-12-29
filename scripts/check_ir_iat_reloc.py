# -*- coding: utf-8 -*-
"""刀2141 「IAT 导入调用重定位按捕获期码位登记」回归判据。

病灶（ffmpeg `libavfilter/vf_bilateral.c`）：
    两侧 `.text`/`.rstr`/`.rdbl`/`.data` 逐字节相同、符号表相同；唯一差异 = `.text`
    重定位 4 条 `__imp_abs` 的 RVA 各少 56（如 LG 31452 → IR 31396）。IR 的 RVA
    落在 `mov rax,[rsp]` 指令中间，正确的 31452 是 `call qword ptr [rip]` 的 disp 字段
    ⟹ 链接后把 abs 的 IAT 地址写进错误位置（真错码）。

根因：`调导入` 的 IAT 路径在**捕获期**用 `尾柒 + 2`（捕获期码位）直接 `缺亥`；
回放期守卫 `内回放中 == 0` 跳过 ⟹ 重定位 RVA 停在捕获期坐标。与刀1170 修的
`导补`（RIP 相对）完全同构，只是这条是绝对 IAT 引用。

修法（刀2141）：新增 `导亥位/导亥槽/导亥数` —— 捕获期只记 `内建填 - 4`（disp 字段位），
`内建回放` 走到该位置时按当前 `码位` 登记 `缺亥`（字节写 4 个 0 占位）。

判据（真实语料，逐字节）：
  · `libavfilter/vf_bilateral.c` 整 `.o` 相同（核心锚，修前必红）；
  · 守卫：`libavformat/apetag.c`（刀2140 锚）、`libavformat/avio.c`（刀2139 锚）、
    `libavformat/aacdec.c`、git `refs.c`、git `list-objects.c`。

用法：python scripts/check_ir_iat_reloc.py [--cc qcc_zh_v2.exe]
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
    ('ff', os.path.join('libavfilter', 'vf_bilateral.c'), '核心锚 vf_bilateral.c', FLAGS_FF),
    ('ff', os.path.join('libavformat', 'apetag.c'), '守卫 apetag.c', FLAGS_FF),
    ('ff', os.path.join('libavformat', 'avio.c'), '守卫 avio.c', FLAGS_FF),
    ('ff', os.path.join('libavformat', 'aacdec.c'), '守卫 aacdec.c', FLAGS_FF),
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
    td = tempfile.mkdtemp(prefix='iatr_')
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
