# -*- coding: utf-8 -*-
"""调用实参里的 `p++` —— 双写判据回归（刀2058）。

病灶：`p++` 在调用实参链里（不经过 `IR发节点`），而 `增减捕获` 的字节只进 `增减缓`；
调用跨度回放是旁路（`内建回放` 整段搬 `内建缓`）⟹ 这条 `++` 的字节没被搬出来
（libjpeg… 不，是 curl `altsvc.c`：少 7 字节读 + `lea` disp32 回填错位）。
缺口机制（`缺口跨/缺口位/缺口源`）虽存在，但 `缺口位 == 跨起`（段首）⟹ 插入位置丢失。

修法：`增减捕获` 的双写判据扩到「该 ++ 属于当前跨度」
（`捕增减同跨` = `调用属[数] == 内捕节[深-1]`）。

判据：两路 `-c` 的 `.text` 必须相同。
  1) 内置最小复现（`sink(p++, "x")`）
  2) 若语料 `altsvc.c` 存在，同时校验

用法：python scripts/check_ir_call_inc.py [--cc qcc_zh_v2.exe]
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
CURL_LIB = os.path.join(CORPUS, 'curl-curl-8_9_1', 'lib')
CURL_FLAGS = ['-I', os.path.join(CORPUS, 'curl_compat.h'),
              '-D', '_WIN32=1', '-D', '__MINGW32__=1', '-D', '__GNUC__=5',
              '-D', 'BUILDING_LIBCURL=1',
              '-D', 'CURL_DISABLE_LDAP=1', '-D', 'CURL_DISABLE_LDAPS=1']

MINI = r'''typedef unsigned long size_t;
extern int sink(int a, const char *s);
extern int sink2(const char *s, int a);
int f(int *p, int q)
{
    int r = 0;
    r += sink((*p)++, "abc");
    r += sink2("def", q++);
    r += sink(*p++, "ghi");
    return r;
}
int main(void) { int v = 0; return f(&v, 1); }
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
    lo, io_ = os.path.join(td, tag + '_l.o'), os.path.join(td, tag + '_i.o')
    env = dict(os.environ)
    env[_QCGEN] = 'legacy'
    r1 = subprocess.run([cc, src, '-c', '-o', lo] + flags, capture_output=True, env=env)
    env[_QCGEN] = 'ir'
    r2 = subprocess.run([cc, src, '-c', '-o', io_] + flags, capture_output=True, env=env)
    if r1.returncode != 0 or r2.returncode != 0:
        msg = (r1.stderr + r2.stderr).decode('gbk', 'replace')
        return False, 'COMPILE FAIL lg=%d ir=%d %s' % (r1.returncode, r2.returncode, msg.strip()[:160])
    a, b = text_of(lo), text_of(io_)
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
    td = tempfile.mkdtemp(prefix='ir_call_inc_')
    fails = 0

    mini = os.path.join(td, 'mini.c')
    open(mini, 'w', encoding='utf-8').write(MINI)
    ok, msg = two_way(cc, mini, [], td, 'mini')
    print('[%s] 最小复现 sink(p++,"x"): %s' % ('PASS' if ok else 'FAIL', msg))
    if not ok:
        fails += 1

    real = os.path.join(CURL_LIB, 'altsvc.c')
    if os.path.isfile(real):
        ok, msg = two_way(cc, real, CURL_FLAGS, td, 'altsvc')
        print('[%s] 语料 curl/lib/altsvc.c: %s' % ('PASS' if ok else 'FAIL', msg))
        if not ok:
            fails += 1
    else:
        print('[SKIP] 语料 altsvc.c 不存在')

    print('=== check_ir_call_inc: %s ===' % ('PASS' if fails == 0 else 'FAIL(%d)' % fails))
    return 0 if fails == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
