# -*- coding: utf-8 -*-
"""IR 赋值接管 vs 调用跨度捕获 —— 双份回归判据（刀2055）。

病灶：`例 节点_赋值` 的 IR 接管是「静默源 → 静默 store → 回滚码位 → `IR发节点` 重放」。
捕获期（`内捕深 > 0`）时 `发字节` 把捕获判据排在 `静默发` 之前 ⟹ 静默那遍照样进
`内建缓`，随后重放再进一遍 ⟹ 回放落地双份。最小形态：
`memset((tp = tmp), 0, 16);`（curl/lib/inet_pton.c L168 的 inet_pton6 首语句）。

本判据：两路 `-c` 产物的 `.text` 必须逐字节相同。
  1) 内置最小复现（不依赖外部语料，恒可跑）
  2) 若语料 `inet_pton.c` 存在，同时校验该真实文件

用法：python scripts/check_ir_assign_capture.py [--cc qcc_zh_v2.exe]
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

MINI = r'''typedef unsigned long size_t;
void *memset(void *, int, size_t);
static int probe(const char *src)
{
    unsigned char tmp[16], *tp;
    int x;
    memset((tp = tmp), 0, 16);
    return (int)(tp - tmp) + x + (int)(src - src);
}
int main(void) { return probe("a"); }
'''

CURL_FLAGS = ['-I', os.path.join(CORPUS, 'curl_compat.h'),
              '-D', '_WIN32=1', '-D', '__MINGW32__=1', '-D', '__GNUC__=5',
              '-D', 'BUILDING_LIBCURL=1',
              '-D', 'CURL_DISABLE_LDAP=1', '-D', 'CURL_DISABLE_LDAPS=1']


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
    td = tempfile.mkdtemp(prefix='ir_assign_capture_')
    fails = 0

    mini = os.path.join(td, 'mini.c')
    open(mini, 'w', encoding='utf-8').write(MINI)
    ok, msg = two_way(cc, mini, [], td, 'mini')
    print('[%s] 最小复现 memset((tp=tmp),0,16): %s' % ('PASS' if ok else 'FAIL', msg))
    if not ok:
        fails += 1

    real = os.path.join(CORPUS, 'curl-curl-8_9_1', 'lib', 'inet_pton.c')
    if os.path.isfile(real):
        ok, msg = two_way(cc, real, CURL_FLAGS, td, 'inet_pton')
        print('[%s] 语料 curl/lib/inet_pton.c: %s' % ('PASS' if ok else 'FAIL', msg))
        if not ok:
            fails += 1
    else:
        print('[SKIP] 语料 inet_pton.c 不存在: %s' % real)

    print('=== check_ir_assign_capture: %s ===' % ('PASS' if fails == 0 else 'FAIL(%d)' % fails))
    return 0 if fails == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
