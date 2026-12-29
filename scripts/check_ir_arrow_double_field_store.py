# -*- coding: utf-8 -*-
"""判据：表达式基箭头成员的双精度字段写走浮点通道（刀2342）

病灶（legacy 真错码，_t/t105.c；ffmpeg libavfilter/avfiltergraph.c avfilter_graph_queue_command 0xf47c）：
- `例 节点_赋值` 的「arrow 写入 带 非-结构体 指针变量 / 表达式基」回落支（`构序 < 0`）
  在非结构体拷贝路径无条件 `码生成(子1); 压栈寄存器(0);` + 整数宽存；对 `(*queue)->time = ts`
  （字段 double）源在 xmm0 却被当整数压栈，落 `push rax` + `mov [rax],rbx`（gcc 金标准 movsd 存）。
- 修法：该支按 `终捌(构序二, 串升)` 分支走 `码生成浮 + 压浮0 → 目标地址 → 弹浮0 → 栈丁/栈丁单`。

判据：
  1. `_t/t105.c`（`(*queue)->time = ts`）双路 `.o` 整文件一致；
  2. ffmpeg `libavfilter/avfiltergraph.c` 双路 `.o` 整文件一致。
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
FFFLAGS = ['-I', os.path.join(C, 'ffmpeg_compat.h'), '-D', '_WIN32=1', '-D', 'HAVE_AV_CONFIG_H=1']

TARGETS = [
    ('t105.c', os.path.join(ROOT, '_t', 't105.c'), []),
    ('avfiltergraph.c', os.path.join(FFROOT, 'libavfilter', 'avfiltergraph.c'), FFFLAGS),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(ROOT, 'qcc_zh_v2.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(ROOT, a.cc)
    if not os.path.exists(cc):
        print('[错误] 找不到编译器: %s' % cc)
        return 2
    out = os.path.join(ROOT, '_t', '_crit_arrow_double_field_store')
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
    return bad


if __name__ == '__main__':
    sys.exit(main())
