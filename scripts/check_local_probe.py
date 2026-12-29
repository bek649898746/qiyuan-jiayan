# -*- coding: utf-8 -*-
"""通用本地探针判据：双后端 -c 字节一致 + -o 运行输出等于期望值。

用法:
  python scripts/check_local_probe.py --cc qcc_zh_v1.exe --src _t/p95.c --expect "30 25 70 15"
  （`\\n` 在 --expect 中表示换行；比较时忽略 CRLF/末尾空白差异。）

通过条件：
  1) legacy / IR 两模式 .o 字节完全相同；
  2) legacy / IR 两模式运行输出均为期望文本（逐行 trim）。
"""
import argparse
import os
import subprocess
import sys

from qcc_codegen import ENV_VAR as _QCGEN  # 唯一真源 (qcc_codegen_single_check)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def norm(txt):
    txt = txt.replace('\r\n', '\n').replace('\r', '\n')
    return '\n'.join(line.rstrip() for line in txt.strip('\n').split('\n'))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(ROOT, 'qcc_zh_v2.exe'))
    ap.add_argument('--src', required=True)
    ap.add_argument('--expect', default=None)
    ap.add_argument('--expect-rc', type=int, default=None)
    ap.add_argument('--outdir', default=None)
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(ROOT, a.cc)
    src = a.src if os.path.isabs(a.src) else os.path.join(ROOT, a.src)
    if not os.path.exists(cc):
        print('[环境] 找不到编译器: %s' % cc)
        return 2
    if not os.path.exists(src):
        print('[环境] 找不到探针: %s' % src)
        return 2
    out = a.outdir or os.path.join(ROOT, '_t', '_crit_local')
    os.makedirs(out, exist_ok=True)
    stem = os.path.splitext(os.path.basename(src))[0]
    base = dict(os.environ)
    base.pop(_QCGEN, None)
    base['QCC_RT_PATH'] = os.path.join(ROOT, 'srclib', 'qcc_rt.c')
    for k in [k for k in base if k.startswith('QCC_DBG') or k == 'QCC_DUMP']:
        base.pop(k, None)
    ir = dict(base)
    ir[_QCGEN] = 'ir'
    exp = norm(a.expect.replace('\\n', '\n')) if a.expect is not None else None
    rc = 0
    objs = {}
    outs = {}
    for tag, env in (('legacy', base), ('ir', ir)):
        obj = os.path.join(out, '%s_%s.o' % (stem, tag))
        exe = os.path.join(out, '%s_%s.exe' % (stem, tag))
        r1 = subprocess.run([cc, src, '-c', '-o', obj], capture_output=True, env=env)
        r2 = subprocess.run([cc, src, '-o', exe], capture_output=True, env=env)
        if r1.returncode or r2.returncode:
            print('[FAIL] %s 编译失败 rc=%d/%d' % (tag, r1.returncode, r2.returncode))
            print((r1.stdout + r1.stderr + r2.stdout + r2.stderr).decode('utf-8', 'replace')[-800:])
            rc = 1
            continue
        objs[tag] = open(obj, 'rb').read()
        p = subprocess.run([exe], capture_output=True)
        txt = (p.stdout or b'').decode('utf-8', 'replace')
        outs[tag] = norm(txt)
        if exp is not None and outs[tag] != exp:
            print('[FAIL] %s 输出 %r（期望 %r）' % (tag, outs[tag], exp))
            rc = 1
        elif a.expect_rc is not None and p.returncode != a.expect_rc:
            print('[FAIL] %s 返回码 %d（期望 %d）' % (tag, p.returncode, a.expect_rc))
            rc = 1
        else:
            print('[PASS] %s 输出 %r rc=%d' % (tag, outs[tag], p.returncode))
    if len(objs) == 2:
        if objs['legacy'] != objs['ir']:
            print('[FAIL] 两模式 .o 不一致: legacy %d B / IR %d B'
                  % (len(objs['legacy']), len(objs['ir'])))
            rc = 1
        else:
            print('[PASS] 两模式 .o 一致 (%d B)' % len(objs['legacy']))
    if len(outs) == 2 and outs['legacy'] != outs['ir']:
        print('[FAIL] 两模式输出不一致')
        rc = 1
    return rc


if __name__ == '__main__':
    sys.exit(main())
