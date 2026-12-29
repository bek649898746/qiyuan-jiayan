# -*- coding: utf-8 -*-
"""缺口插入后的 rel32 槽位平移回归（刀2058b）。

病灶：`内建回放` 在缺口插入**之前**调 `内副移(节, 码位)` 物化 `宽伍`（字符串/lea 地址槽），
缺口插入后只右移了 `待写位/待写值` 与 `实凶[].段次`，漏掉 `宽伍[].旁退` / `标物位` / `标物值`
⟹ 落在插入点之后的 `lea` disp32 仍写回旧槽位（= 正确槽位 − 缺口长度），覆盖 `++` 序列。

判据：两路 `-c` 的 `.text` 逐字节相同。
  1) 最小复现：`strspn(++p, "0123...")`（跨度内同时有 `++` 与字符串 lea）
  2) 真实文件：curl `lib/altsvc.c`（`Curl_altsvc_parse` 的 L538）

用法：python scripts/check_ir_gap_shift.py [--cc qcc_zh_v2.exe]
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
extern size_t strspn(const char *s, const char *a);
extern int sink(int x);

int f(char *p)
{
    return sink((int)strspn(++p, "0123456789abcdef"));
}

int main(void)
{
    char b[8] = "ab";
    return f(b);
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
        if d[b:b + 8].rstrip(b'\x00') == b'.text':
            rawsz, rawptr = struct.unpack_from('<II', d, b + 16)
            return d[rawptr:rawptr + rawsz]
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
        print('CC 不存在: %s' % cc)
        return 2
    td = tempfile.mkdtemp(prefix='gapshift_')
    mini = os.path.join(td, 'mini_gap_shift.c')
    open(mini, 'w', encoding='utf-8').write(MINI)

    bad = 0
    for tag, src, flags in (
        ('mini', mini, []),
        ('altsvc.c', os.path.join(CURL_LIB, 'altsvc.c'), CURL_FLAGS),
    ):
        if tag != 'mini' and not os.path.isfile(src):
            print('%-10s SKIP（语料缺失）' % tag)
            continue
        ok, msg = two_way(cc, src, flags, td, tag.replace('.', '_'))
        print('%-10s %s  %s' % (tag, 'PASS' if ok else 'FAIL', msg))
        if not ok:
            bad += 1
    print('判据结果: %s（失败 %d）' % ('PASS' if bad == 0 else 'FAIL', bad))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
