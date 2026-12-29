#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""check_wincrypt_calg.py —— 内建 <wincrypt.h> CALG_* 常量纠错判据（R22 WINCRYPT-CALG）

背景（2026-12-23 虾米 · R22 根治；R20/R21 后 curl 余留 1 BOTH-FAIL `lib/md4.c`）：
  内建 `<wincrypt.h>`（刀2018 子集）里 `CALG_MD5` 值误写 0x8001（Win32 wincrypt.h 实际：
  CALG_MD2=0x8001 / CALG_MD4=0x8002 / CALG_MD5=0x8003），且缺 CALG_MD4。
  curl `lib/md4.c`（USE_WIN32_CRYPTO 分支）调用 `CryptCreateHash(..., CALG_MD4, ...)` ⟹ A1001。
  修：按 Win32 wincrypt.h 纠正 CALG_MD2/MD4/MD5 常量值（错就修；共享内建头，非按语料特判）。

判据（全部通过才 PASS）：
  S1 静态防回退：主源内建 <wincrypt.h> 含 CALG_MD2=0x8001 / CALG_MD4=0x8002 / CALG_MD5=0x8003 与 R22 标注
  B1 运行态：<wincrypt.h> 常量值 CALG_MD2/MD4/MD5/SHA_256 legacy/IR 两路运行输出 == 期望
  B2 编译态（可选：本机有 curl 语料时）：lib/md4.c legacy/IR `-c` rc=0 且产物逐字节相同（无 curl 语料时 SKIP）
  F1 `check_ir_owns_codegen.py` 16 条全绿 · F2 `check_ir_forms.py` 25/25

用法：python scripts\\check_wincrypt_calg.py [--cc qcc_zh_v2.exe]
退出码：0 = PASS；1 = FAIL；2 = 环境未就绪
"""
from qcc_codegen import ENV_VAR as _QCGEN
import argparse
import hashlib
import os
import subprocess
import sys
import tempfile

sys.stdout.reconfigure(encoding='utf-8', errors='replace')

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAIN = os.path.join(ROOT, 'srclib_jiayan', 'qcc_zh.jy')
CORPUS = r'D:\qiyuan_home\corpus'
CURL_MD4 = os.path.join(CORPUS, 'curl-curl-8_9_1', 'lib', 'md4.c')

B1 = r'''#include <stdio.h>
#include <wincrypt.h>
int main(void) {
    ALG_ID a = CALG_MD4;
    printf("%d %d %d %d %d\n", (int)CALG_MD2, (int)CALG_MD4, (int)CALG_MD5, (int)CALG_SHA_256, (int)a);
    return 0;
}
'''
B1_EXPECT = '32769 32770 32771 32780 32770'


def run_cc(exe, args, env_extra=None):
    env = dict(os.environ)
    env[_QCGEN] = 'legacy'
    if env_extra:
        env.update(env_extra)
    rt = os.path.join(ROOT, 'srclib', 'qcc_rt.c')
    if os.path.exists(rt):
        env['QCC_RT_PATH'] = rt
    p = subprocess.run([exe] + args, capture_output=True, text=True,
                       encoding='utf-8', errors='replace', env=env)
    return p.returncode, (p.stdout or '') + (p.stderr or '')


def norm(txt):
    return '\n'.join(l.rstrip() for l in txt.replace('\r\n', '\n').strip().splitlines())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(ROOT, 'qcc_zh_v2.exe'))
    a = ap.parse_args()
    exe = a.cc if os.path.isabs(a.cc) else os.path.join(ROOT, a.cc)
    if not os.path.exists(exe):
        print(f'[环境] 找不到编译器: {exe}')
        return 2
    if not os.path.exists(MAIN):
        print(f'[环境] 找不到主源: {MAIN}')
        return 2

    bad = 0
    print('=' * 74)
    print('  内建 <wincrypt.h> CALG_* 常量判据（R22 WINCRYPT-CALG）')
    print(f'  编译器: {exe}')
    print('=' * 74)

    src = open(MAIN, encoding='utf-8').read()
    ok_s = ('R22 (2026-12-23): CALG_MD2/MD4/MD5' in src
            and '#define CALG_MD2 0x8001\\n#define CALG_MD4 0x8002\\n#define CALG_MD5 0x8003' in src)
    if not ok_s:
        bad += 1
    print('%-4s %-24s %s' % ('PASS' if ok_s else 'FAIL', 'S1_修标注',
                             '内建 wincrypt.h CALG_MD2/MD4/MD5 值正确 + R22 标注' if ok_s else '未找到 R22 标注或常量值'))

    tmp = tempfile.mkdtemp(prefix='wincalg_', dir=os.environ.get('TEMP'))
    p1 = os.path.join(tmp, 'B1_wincalg.c')
    with open(p1, 'w', encoding='utf-8', newline='\n') as f:
        f.write(B1)
    outs = {}
    for mode, env in (('lg', None), ('ir', {_QCGEN: 'ir'})):
        exe_o = os.path.join(tmp, 'b1_%s.exe' % mode)
        rc, out = run_cc(exe, [p1, '-o', exe_o], env)
        if rc != 0:
            bad += 1
            print('FAIL B1 %s 编译失败 rc=%d %s' % (mode, rc, out[:160]))
            break
        erc, eout = run_cc(exe_o, [])
        outs[mode] = (erc, norm(eout))
    if len(outs) == 2:
        ok = (outs['lg'] == outs['ir'] and outs['lg'][0] == 0 and outs['lg'][1] == B1_EXPECT)
        if not ok:
            bad += 1
        print('%-4s %-24s lg_rc=%d out=%r' % ('PASS' if ok else 'FAIL', 'B1_wincrypt_calg_values',
              outs['lg'][0], outs['lg'][1][:120]))
        if not ok:
            print('     want=%r' % B1_EXPECT)

    if os.path.exists(CURL_MD4):
        flags = ['-I', os.path.join(CORPUS, 'curl_compat.h'), '-D', '_WIN32=1', '-D', '__MINGW32__=1',
                 '-D', '__GNUC__=5', '-D', 'BUILDING_LIBCURL=1',
                 '-D', 'CURL_DISABLE_LDAP=1', '-D', 'CURL_DISABLE_LDAPS=1']
        hs = {}
        for mode, env in (('lg', None), ('ir', {_QCGEN: 'ir'})):
            o = os.path.join(tmp, 'b2_%s.o' % mode)
            rc, out = run_cc(exe, [CURL_MD4, '-c', '-o', o] + flags, env)
            hs[mode] = (rc, hashlib.sha256(open(o, 'rb').read()).hexdigest()[:12] if rc == 0 and os.path.exists(o) else 'FAIL')
            if rc != 0:
                print('     %s err: %s' % (mode, out.strip().splitlines()[-1][:160] if out.strip() else ''))
        ok2 = hs['lg'] == hs['ir'] and hs['lg'][0] == 0
        if not ok2:
            bad += 1
        print('%-4s %-24s LG=%s IR=%s' % ('PASS' if ok2 else 'FAIL', 'B2_curl_md4_compile',
                                          '%s/%s' % hs['lg'], '%s/%s' % hs['ir']))
    else:
        print('SKIP %-24s 无 curl 语料' % 'B2_curl_md4_compile')

    for tag, sname, needle in (('F1_owns', 'check_ir_owns_codegen.py', 'IR 十六条判据全绿'),
                               ('F2_forms', 'check_ir_forms.py', '形态族：25/25 通过')):
        cp = os.path.join(ROOT, 'scripts', sname)
        r = subprocess.run([sys.executable, '-X', 'utf8', cp, '--cc', exe],
                           capture_output=True, text=True, encoding='utf-8', errors='replace')
        out = (r.stdout or '') + (r.stderr or '')
        ok = (r.returncode == 0 and needle in out)
        if not ok:
            bad += 1
        print('%-4s %-24s %s' % ('PASS' if ok else 'FAIL', tag,
                                 needle if ok else ('%s rc=%d' % (sname, r.returncode))))

    print()
    if bad == 0:
        print('[通过 PASS] 内建 wincrypt CALG 常量判据全绿（S1/B1/B2/F1/F2）')
        return 0
    print(f'[FAIL] 失败 {bad} 项')
    return 1


if __name__ == '__main__':
    sys.exit(main())
