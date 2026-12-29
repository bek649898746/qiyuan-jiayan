#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""check_ir_olevels —— M-30 优化级分级（-O0 / -O1 / -O2）判据。

断言（同一 C 探针分别按 默认 / -O0 / -O1 / -O2 / -O 编成 exe 并运行）：
  1. 五档全部 compile rc=0、运行 rc=0、stdout 完全一致且 == gcc 金标准期望
     （`20 4 39 0` + cast-chain 行 `-2147483648 -2147483648 -2147483648 4294967295`；
      M-40: 探针含 `(long long)(int)(u + 0u)` / `(long long)(int)0x80000000u` / `(long long)(int)arr[i]`
      / `(long long)(unsigned int)arr[2]` —— 先截32 透明 cast 链的 32→64 符号/零扩展是语义，
      -O0 也不得关闭；原仅比三档互相一致，三档一致错也会漏过）；
  2. 默认 == -O1：产物 SHA256 相同（默认级别 = -O1，不改变现行默认链）；
  3. -O0 != -O1：产物 SHA256 不同（-O0 关常量折叠/代数恒等/幂二除 ⟹ 真实代码生成差异）；
  4. -O2 == -O：产物 SHA256 相同；且在 QCC_IR_STATS=1 下：
       - -O2 的 `muted` 总和 > 0（IR 主路接管：静默首遍 + 回放）；
       - -O1 的 `muted` 总和 > 0（2026-12-26 全转正：-O1 默认亦 IR 接管）；
       - -O2 --no-mid-all 产物 == -O1（K7 2026-12-27：-O2 可因中端 pass（dce/rot/lea）与 -O1 不同，五档运行输出
         仍逐档 == gcc 金标准；关全部中端 pass 后回 -O1 字节 parity）；
  5. -O0 + IR 环境变量（qcc_codegen.ENV_VAR=ir）：`muted` 总和 == 0 且产物 SHA256 == -O0（-O0 强制关 IR 接管）；
  6. verifier：各档 [IR-VERIFY] ... 违例=0 -> PASS。

用法: python -X utf8 scripts/check_ir_olevels.py [--cc qcc_zh_seed.exe]
退出码: 0 = PASS / 1 = RED
"""
import argparse
from qcc_codegen import ENV_VAR as _QCGEN  # 唯一真源 (qcc_codegen_single_check)
import hashlib
import os
import re
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from qcc_tmp import tmp_dir  # noqa: E402

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RT = os.path.join(REPO, 'srclib', 'qcc_rt.c')

SRC = r'''#include <stdio.h>
static int acc(int n) {
    int i, s = 0;
    for (i = 0; i < n; i++) {
        if ((i & 1) == 0) s += i; else s += i * 3;
    }
    return s;
}
static unsigned int arr[4] = {1u, 0x80000000u, 0xffffffffu, 0x7fffffffu};
int main(void) {
    int k = 2 + 3;
    int z = k * 4;
    int w = 8 / 2;
    unsigned int u = 0x80000000u;
    int i = 1;
    long long a = (long long)(int)(u + 0u);
    long long b = (long long)(int)0x80000000u;
    long long c = (long long)(int)arr[i];
    long long d = (long long)(unsigned int)arr[2];
    printf("%d %d %d %d\n", z, w, acc(7), acc(0));
    printf("%lld %lld %lld %lld\n", a, b, c, d);
    return 0;
}
'''
# gcc -O0 golden: 20 4 39 0 / -2147483648 -2147483648 -2147483648 4294967295
EXPECT_OUT = '20 4 39 0\n-2147483648 -2147483648 -2147483648 4294967295'


def dec(b):
    for enc in ('utf-8', 'gbk'):
        try:
            return b.decode(enc)
        except UnicodeDecodeError:
            pass
    return b.decode('utf-8', 'replace')


def sha(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for c in iter(lambda: f.read(1 << 20), b''):
            h.update(c)
    return h.hexdigest()


def muted_sum(text):
    s = 0
    for m in re.finditer(r'\[IR-STATS\] .*?\bmuted=(\d+)', text):
        s += int(m.group(1))
    return s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(REPO, 'qcc_zh_seed.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(REPO, a.cc)
    w = tmp_dir('qcc_irolev')
    bad = []
    try:
        src = os.path.join(w, 'olevel.c')
        with open(src, 'w', encoding='ascii', newline='\n') as f:
            f.write(SRC)
        base_env = {k: v for k, v in os.environ.items()
                    if k not in (_QCGEN, 'QCC_IR_STATS', 'QCC_DUMP', 'QCC_IR_VERIFY')}
        base_env['QCC_RT_PATH'] = RT
        cases = [
            ('default', [], None),
            ('O0', ['-O0'], None),
            ('O1', ['-O1'], None),
            ('O2', ['-O2'], None),
            ('O', ['-O'], None),
            ('O2_alloff', ['-O2', '--no-mid-all'], None),
            ('O0_env_ir', ['-O0'], {_QCGEN: 'ir'}),
        ]
        res = {}
        for tag, flags, extra in cases:
            env = dict(base_env)
            env['QCC_IR_STATS'] = '1'
            if extra:
                env.update(extra)
            exe = os.path.join(w, tag + '.exe')
            r = subprocess.run([cc] + flags + [src, '-o', exe], capture_output=True, env=env, cwd=w)
            text = dec((r.stdout or b'') + (r.stderr or b''))
            run_rc, run_out = None, None
            if r.returncode == 0 and os.path.exists(exe):
                rr = subprocess.run([exe], capture_output=True, cwd=w)
                run_rc = rr.returncode
                run_out = dec(rr.stdout or b'').strip()
            res[tag] = dict(rc=r.returncode, sha=sha(exe) if os.path.exists(exe) else None,
                            run_rc=run_rc, run_out=run_out, muted=muted_sum(text),
                            verify=bool(re.search(r'\[IR-VERIFY\][^\n]*违例=0[^\n]*-> PASS', text)))
            x = res[tag]
            ok = (x['rc'] == 0 and x['run_rc'] == 0 and x['run_out'] == EXPECT_OUT and x['verify'])
            print('%s %-10s compile_rc=%s run_rc=%s out=%r muted=%d verify=%s sha=%s' % (
                'PASS' if ok else 'FAIL', tag, x['rc'], x['run_rc'], x['run_out'],
                x['muted'], 'PASS' if x['verify'] else 'FAIL', (x['sha'] or '')[:16]))
            if not ok:
                bad.append(tag)

        def chk(cond, msg):
            print('%s %s' % ('PASS' if cond else 'FAIL', msg))
            if not cond:
                bad.append(msg)

        if all(res.get(k, {}).get('sha') for k in ('default', 'O0', 'O1', 'O2', 'O', 'O2_alloff', 'O0_env_ir')):
            chk(res['default']['sha'] == res['O1']['sha'], '默认 == -O1（产物 SHA 相同）')
            chk(res['O0']['sha'] != res['O1']['sha'], '-O0 != -O1（关折叠 ⟹ 产物 SHA 不同）')
            chk(res['O2']['sha'] == res['O']['sha'], '-O2 == -O（产物 SHA 相同）')
            chk(res['O2_alloff']['sha'] == res['O1']['sha'], '-O2 --no-mid-all == -O1（关中端 pass 回 -O1 字节 parity；-O2 可因中端 pass 变，运行输出逐档 == gcc 金标准）')
            chk(res['O2']['muted'] > 0, '-O2 IR 主路接管（muted 总和=%d > 0）' % res['O2']['muted'])
            chk(res['O1']['muted'] > 0, '-O1 IR 主路接管（默认档口径，muted 总和=%d > 0）' % res['O1']['muted'])
            chk(res['O0']['muted'] == 0, '-O0 未接管（muted 总和=0）')
            chk(res['O0_env_ir']['muted'] == 0, '-O0 + ENV_VAR=ir 仍不接管（-O0 关 IR 接管）')
            chk(res['O0_env_ir']['sha'] == res['O0']['sha'], '-O0 + ENV_VAR=ir 产物 == -O0')
        else:
            bad.append('missing-product')
    finally:
        shutil.rmtree(w, ignore_errors=True)
    print('== 优化级分级判据: %s ==' % ('PASS' if not bad else 'FAIL (%s)' % ','.join(bad)))
    return 0 if not bad else 1


if __name__ == '__main__':
    sys.exit(main())
