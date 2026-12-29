# -*- coding: utf-8 -*-
"""`-c` 下「赋值整段捕获」内的 `++` 字节归属 —— 回归判据（刀2056）。

病灶：`发字节` 的 `增减捕获` 分支只在 `!链接模式`（-o）时双写 `内建缓`，`-c` 下 `++` 只进
`增减缓`。而 `抽存` 的 `捕S8` 整段捕获只收 `内建缓` ⟹ 捕获段缺 `++`，重放时 `回放增减`
提前补发 ⟹ `push` 与自增顺序颠倒，`pop %rbx` 拿到 elemptr 而非 workspaceptr，
`movss` 写错地址（libjpeg `convsamp_float` 的 `*workspaceptr++ = (float)(*elemptr++ - 128)`）。

判据：两路 `-c` 产物的 `.text` 必须逐字节相同。
  1) 内置最小复现（循环 + `sample_data[elemr] + start_col`，恒可跑）
  2) 若语料 `jcdctmgr.c` 存在，同时校验该真实文件

用法：python scripts/check_ir_inc_capture.py [--cc qcc_zh_v2.exe]
退出码：0 = 两路相同；1 = 有差异 / 编译失败。
"""
from qcc_codegen import ENV_VAR as _QCGEN
import argparse
import os
import struct
import subprocess
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CORPUS = r'D:\qiyuan_home\corpus'
LIBJPEG = os.path.join(CORPUS, 'libjpeg-turbo-3.0.3')

MINI = r'''typedef unsigned long size_t;
#define DCTSIZE 8
#define CENTERJSAMPLE 128
float g_buf[64];
char g_rows[8][8];
void conv(char **sample_data, int start_col, float *workspace)
{
    float *workspaceptr;
    char *elemptr;
    int elemr;
    workspaceptr = workspace;
    for (elemr = 0; elemr < DCTSIZE; elemr++) {
        elemptr = sample_data[elemr] + start_col;
        *workspaceptr++ = (float)((*elemptr++) - CENTERJSAMPLE);
        *workspaceptr++ = (float)((*elemptr++) - CENTERJSAMPLE);
        *workspaceptr++ = (float)((*elemptr++) - CENTERJSAMPLE);
        *workspaceptr++ = (float)((*elemptr++) - CENTERJSAMPLE);
        *workspaceptr++ = (float)((*elemptr++) - CENTERJSAMPLE);
        *workspaceptr++ = (float)((*elemptr++) - CENTERJSAMPLE);
        *workspaceptr++ = (float)((*elemptr++) - CENTERJSAMPLE);
        *workspaceptr++ = (float)((*elemptr++) - CENTERJSAMPLE);
    }
}
int main(void)
{
    char *rows[8];
    int i;
    for (i = 0; i < 8; i++) rows[i] = g_rows[i];
    conv(rows, 0, g_buf);
    return (int)g_buf[0];
}
'''


def text_of(p):
    d = open(p, 'rb').read()
    if len(d) < 20:
        return None
    nsec = struct.unpack_from('<H', d, 2)[0]
    optsz = struct.unpack_from('<H', d, 16)[0]
    off = 20 + optsz
    for i in range(nsec):
        b = off + i * 40
        if d[b:b+8].rstrip(b'\x00') == b'.text':
            rawsz, rawptr = struct.unpack_from('<II', d, b + 16)
            return d[rawptr:rawptr+rawsz]
    return None


def two_way(cc, src, flags, td, tag):
    lo = os.path.join(td, tag + '_l.o')
    io_ = os.path.join(td, tag + '_i.o')
    env = dict(os.environ)
    env[_QCGEN] = 'legacy'
    r1 = subprocess.run([cc, src, '-c', '-o', lo] + flags, capture_output=True, env=env)
    env[_QCGEN] = 'ir'
    r2 = subprocess.run([cc, src, '-c', '-o', io_] + flags, capture_output=True, env=env)
    if r1.returncode != 0 or r2.returncode != 0:
        msg = (r1.stderr + r2.stderr).decode('gbk', 'replace')
        return False, 'COMPILE FAIL lg=%d ir=%d %s' % (r1.returncode, r2.returncode, msg.strip()[:160])
    a = text_of(lo)
    b = text_of(io_)
    if a is None or b is None:
        return False, 'NO .text'
    if a == b:
        return True, 'SAME .text=%d' % len(a)
    f = next((i for i in range(min(len(a), len(b))) if a[i] != b[i]), min(len(a), len(b)))
    return False, 'DIFF LG=%d IR=%d delta=%+d first=%d' % (len(a), len(b), len(b) - len(a), f)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(REPO, 'qcc_zh_v2.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(REPO, a.cc)
    if not os.path.isfile(cc):
        print('MISSING cc: %s' % cc)
        return 1
    td = tempfile.mkdtemp(prefix='ir_inc_capture_')
    fails = 0

    mini = os.path.join(td, 'mini.c')
    open(mini, 'w', encoding='utf-8').write(MINI)
    ok, msg = two_way(cc, mini, [], td, 'mini')
    print('[%s] 最小复现 convsamp_float 形态: %s' % ('PASS' if ok else 'FAIL', msg))
    if not ok:
        fails += 1

    real = os.path.join(LIBJPEG, 'jcdctmgr.c')
    if os.path.isfile(real):
        ok, msg = two_way(cc, real, ['-I', LIBJPEG], td, 'jcdctmgr')
        print('[%s] 语料 libjpeg/jcdctmgr.c: %s' % ('PASS' if ok else 'FAIL', msg))
        if not ok:
            fails += 1
    else:
        print('[SKIP] 语料 jcdctmgr.c 不存在: %s' % real)

    print('=== check_ir_inc_capture: %s ===' % ('PASS' if fails == 0 else 'FAIL(%d)' % fails))
    return 0 if fails == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
