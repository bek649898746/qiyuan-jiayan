# -*- coding: utf-8 -*-
"""成员/箭头数组元素作实参：类型判定回归（刀2106）。

判据（三条都要过）：
  1. `_t/clearall.c`：legacy 与 IR 的 `.o` SHA256 相同
     （`f(cookies->cookies[i])` —— 字段名与参数同名时不得把指针按根结构体传值）
  2. `_t/clearall_rt.c`：**两路产物运行都必须 `seen=63` 且 rc=0**
     （语义闸：legacy 原先按 536B 结构体传值，被调方收到栈地址 ⟹ seen=0）
  3. `curl/cookie.c`：真实语料 `.o` SHA256 相同

用法：python scripts/check_member_arr_byval.py [--cc qcc_zh_v2.exe]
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

FLAGS_CURL = ['-I', os.path.join(CORPUS, 'curl_compat.h'),
              '-D', '_WIN32=1', '-D', '__MINGW32__=1', '-D', '__GNUC__=5',
              '-D', 'BUILDING_LIBCURL=1', '-D', 'CURL_DISABLE_LDAP=1', '-D', 'CURL_DISABLE_LDAPS=1']


def h(p):
    return hashlib.sha256(open(p, 'rb').read()).hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(REPO, 'qcc_zh_v2.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(REPO, a.cc)
    if not os.path.isfile(cc):
        print('SKIP（cc 缺失：%s）' % cc)
        return 0
    td = tempfile.mkdtemp(prefix='memarr_')
    bad = skip = 0

    # 1) .o 对照：clearall.c
    src = os.path.join(REPO, '_t', 'clearall.c')
    if os.path.isfile(src):
        lo, iob = os.path.join(td, 'cl_l.o'), os.path.join(td, 'cl_i.o')
        e = dict(os.environ); e[_QCGEN] = 'legacy'
        r1 = subprocess.run([cc, src, '-c', '-o', lo], capture_output=True, env=e)
        e[_QCGEN] = 'ir'
        r2 = subprocess.run([cc, src, '-c', '-o', iob], capture_output=True, env=e)
        if r1.returncode or r2.returncode:
            print('FAIL _t/clearall.c COMPILE lg=%d ir=%d' % (r1.returncode, r2.returncode)); bad += 1
        else:
            ok = h(lo) == h(iob)
            print('%-4s %-24s LG=%s IR=%s' % ('PASS' if ok else 'FAIL', '_t/clearall.c', h(lo)[:12], h(iob)[:12]))
            bad += 0 if ok else 1
    else:
        print('SKIP _t/clearall.c（缺文件）'); skip += 1

    # 2) 语义闸：两路产物运行
    src = os.path.join(REPO, '_t', 'clearall_rt.c')
    if os.path.isfile(src):
        for tag in ('LEG', 'IR'):
            exe = os.path.join(td, 'rt_%s.exe' % tag)
            e = dict(os.environ)
            if tag == 'IR':
                e[_QCGEN] = 'ir'
            else:
                e[_QCGEN] = 'legacy'
            r = subprocess.run([cc, src, '-o', exe], capture_output=True, env=e)
            if r.returncode or not os.path.isfile(exe):
                print('FAIL runtime %s COMPILE rc=%d' % (tag, r.returncode)); bad += 1; continue
            rr = subprocess.run([exe], capture_output=True)
            out = (rr.stdout or b'').decode('latin1', 'replace').strip()
            ok = (rr.returncode == 0 and 'seen=63' in out)
            print('%-4s runtime %-16s rc=%d out=%s' % ('PASS' if ok else 'FAIL', tag, rr.returncode, out.replace('\n', ' ')[:60]))
            bad += 0 if ok else 1
    else:
        print('SKIP _t/clearall_rt.c（缺文件）'); skip += 1

    # 3) 真实语料：cookie.c
    src = os.path.join(CURL, 'cookie.c')
    if os.path.isfile(src):
        lo, iob = os.path.join(td, 'ck_l.o'), os.path.join(td, 'ck_i.o')
        e = dict(os.environ); e[_QCGEN] = 'legacy'
        r1 = subprocess.run([cc, src, '-c', '-o', lo] + FLAGS_CURL, capture_output=True, env=e)
        e[_QCGEN] = 'ir'
        r2 = subprocess.run([cc, src, '-c', '-o', iob] + FLAGS_CURL, capture_output=True, env=e)
        if r1.returncode or r2.returncode:
            print('FAIL curl/cookie.c COMPILE lg=%d ir=%d' % (r1.returncode, r2.returncode)); bad += 1
        else:
            ok = h(lo) == h(iob)
            print('%-4s %-24s LG=%s IR=%s' % ('PASS' if ok else 'FAIL', 'curl/cookie.c', h(lo)[:12], h(iob)[:12]))
            bad += 0 if ok else 1
    else:
        print('SKIP curl/cookie.c（语料缺失）'); skip += 1

    print('判据结果: %s（失败 %d，跳过 %d）' % ('PASS' if bad == 0 else 'FAIL', bad, skip))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
