# -*- coding: utf-8 -*-
"""成员基地址口径回归（刀2103/2104）。

判据：下列文件 legacy 与 IR 的 **.o 全量 SHA256 相同** ——
  · `curl/select.c`（`(&fd_set_var)->fd_array[fd_count++] = s`，FD_SET 宏：
    取址基的成员是**内联数组** ⟹ 不得再解引用；态 33 的浮性按 `末凶一/字段是否指` 分流）
  · `curl/bufq.c`（`&chunk->x.data[off]`：下标基是**成员链读**（态 6）⟹ 必须走地址口径，
    不得把 `data[0]` 载入当基址）
  · `lua/lcode.c`（态 6 + 免解 + 素宽 8 + 指针级：刀759 的解引用仍须保留，防回归）
  · `curl/progress.c`（态 41 结构体数组元素拷贝，防回归）

用法：python scripts/check_ir_member_addr_caliber.py [--cc qcc_zh_v2.exe]
"""
from qcc_codegen import ENV_VAR as _QCGEN
import argparse
import hashlib
import os
import subprocess
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CORPUS = r'D:\qiyuan_home\corpus'
CURL = os.path.join(CORPUS, 'curl-curl-8_9_1', 'lib')
LUA = os.path.join(CORPUS, 'lua-5.4.7')

FLAGS_CURL = ['-I', os.path.join(CORPUS, 'curl_compat.h'),
              '-D', '_WIN32=1', '-D', '__MINGW32__=1', '-D', '__GNUC__=5',
              '-D', 'BUILDING_LIBCURL=1', '-D', 'CURL_DISABLE_LDAP=1', '-D', 'CURL_DISABLE_LDAPS=1']
FLAGS_LUA = ['-I', LUA]

CASES = [
    ('curl/select.c', os.path.join(CURL, 'select.c'), FLAGS_CURL),
    ('curl/bufq.c', os.path.join(CURL, 'bufq.c'), FLAGS_CURL),
    ('curl/progress.c', os.path.join(CURL, 'progress.c'), FLAGS_CURL),
    ('lua/lcode.c', os.path.join(LUA, 'lcode.c'), FLAGS_LUA),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(REPO, 'qcc_zh_v2.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(REPO, a.cc)
    if not os.path.isfile(cc):
        print('SKIP（cc 缺失：%s）' % cc)
        return 0
    td = tempfile.mkdtemp(prefix='memaddr_')
    bad = skip = 0
    for name, src, flags in CASES:
        if not os.path.isfile(src):
            print('SKIP %-24s（语料缺失）' % name)
            skip += 1
            continue
        lo, iob = os.path.join(td, 'l.o'), os.path.join(td, 'i.o')
        e = dict(os.environ)
        e[_QCGEN] = 'legacy'
        r1 = subprocess.run([cc, src, '-c', '-o', lo] + flags, capture_output=True, env=e)
        e[_QCGEN] = 'ir'
        r2 = subprocess.run([cc, src, '-c', '-o', iob] + flags, capture_output=True, env=e)
        if r1.returncode or r2.returncode:
            print('FAIL %-24s COMPILE lg=%d ir=%d' % (name, r1.returncode, r2.returncode))
            bad += 1
            continue
        h1 = hashlib.sha256(open(lo, 'rb').read()).hexdigest()
        h2 = hashlib.sha256(open(iob, 'rb').read()).hexdigest()
        ok = h1 == h2
        if not ok:
            bad += 1
        print('%-4s %-24s LG=%s IR=%s' % ('PASS' if ok else 'FAIL', name, h1[:12], h2[:12]))
    print('判据结果: %s（失败 %d，跳过 %d）' % ('PASS' if bad == 0 else 'FAIL', bad, skip))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
