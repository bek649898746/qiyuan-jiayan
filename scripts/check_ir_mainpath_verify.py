#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""check_ir_mainpath_verify.py — S0-3 IR 正确性 + 结构 verifier 主路判据

判据：
  1. IR 后端（`qcc_codegen.ENV_VAR=ir`）编译 loop.c 两次：必须 rc=0、输出 45、rc_run=0，绝不出现
     「编译 rc=0 + 产物运行 0xC0000005」；两次产物哈希一致（确定性）。
  2. 每次编译（IR 与 legacy 都）在主编译路径打印
     `[IR-VERIFY] 结构校验: ... 违例=0 ... -> PASS`
     （CFG 双向 + 支配树深度 + def-use 覆盖；违例则编译器响亮退出）。
  3. loop.c legacy 编译同样输出 45，且 verifier PASS。

用法: python -X utf8 scripts\\check_ir_mainpath_verify.py --cc qcc_zh_seed.exe [--json out.json]
退出码: 0 = PASS / 1 = FAIL / 2 = 环境错误
"""
import argparse
from qcc_codegen import ENV_VAR as _QCGEN  # 唯一真源 (qcc_codegen_single_check)
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from guarded_run import run_once  # noqa: E402

LOOP_SRC = r'''#include <stdio.h>
int main(void) {
    int i, s = 0;
    for (i = 0; i < 10; i++) s += i;
    printf("%d\n", s);
    return 0;
}
'''
VERIFY_RE = re.compile(r'\[IR-VERIFY\] 结构校验: 块=(\d+) 检查=(\d+) 违例=(\d+) .*-> (PASS|FAIL)')


def sha8(path):
    return hashlib.sha256(open(path, 'rb').read()).hexdigest()[:8].upper()


def clean_env(extra=None):
    e = dict(os.environ)
    for k in (_QCGEN, 'QCC_IR_STATS', 'QCC_RT_PATH', 'QCC_RT_DCE', 'QCC_TEST_BIN',
              'QCC_DBG_TIME', 'QCC_MEM_REPORT', 'QCC_DUMP', 'QCC_IR_VERIFY', 'QCC_IR_FOLD'):
        e.pop(k, None)
    if extra:
        e.update(extra)
    return e


def compile_once(cc, src, out, env_extra, timeout=180):
    r = subprocess.run([cc, src, '-o', out], cwd=ROOT, env=clean_env(env_extra),
                       capture_output=True, timeout=timeout)
    txt = ((r.stdout or b'') + (r.stderr or b'')).decode('utf-8', 'replace')
    return r.returncode, txt


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default='qcc_zh_seed.exe')
    ap.add_argument('--json', default='')
    a = ap.parse_args()
    cc = os.path.abspath(os.path.join(ROOT, a.cc)) if not os.path.isabs(a.cc) else a.cc
    if not os.path.exists(cc):
        print('[RED] 编译器不存在: %s' % cc)
        return 2
    wd = tempfile.mkdtemp(prefix='_irmain_')
    res = {'cc': cc, 'cc_sha8': sha8(cc), 'cases': []}
    bad = []
    try:
        src = os.path.join(wd, 'loop.c')
        open(src, 'w', encoding='ascii', newline='\n').write(LOOP_SRC)
        for mode in ('ir', 'ir', 'legacy'):
            env = {'QCC_IR_VERIFY': '1'}
            if mode == 'ir':
                env[_QCGEN] = 'ir'
            tag = '%s_%d' % (mode, len(res['cases']) + 1)
            exe = os.path.join(wd, tag + '.exe')
            rc, txt = compile_once(cc, src, exe, env)
            m = VERIFY_RE.search(txt)
            v_ok = bool(m) and m.group(4) == 'PASS' and int(m.group(3)) == 0
            rec = {'case': tag, 'mode': mode, 'compile_rc': rc,
                   'verifier': m.group(0) if m else None, 'verifier_ok': v_ok,
                   'exe_exists': os.path.exists(exe)}
            if not v_ok:
                bad.append('%s: verifier line missing/failed: %r' % (tag, txt[-400:]))
            if rc != 0:
                bad.append('%s: compile rc=%s %s' % (tag, rc, txt[-300:]))
            if os.path.exists(exe):
                rec['exe_sha8'] = sha8(exe)
                run = run_once([exe], cwd=wd, timeout=5.0, mem_limit_mb=128)
                rec['run_rc'] = run['rc']
                rec['run_out'] = run['out'].strip()
                rec['peak_commit_mb'] = run['peak_commit_mb']
                if run['rc'] != 0 or run['out'].strip() != '45':
                    bad.append('%s: run rc=%s out=%r' % (tag, run['rc'], run['out']))
            else:
                bad.append('%s: exe missing' % tag)
            res['cases'].append(rec)
            print('%-10s compile_rc=%s verifier=%s exe=%s run_rc=%s out=%r' % (
                tag, rc, 'PASS' if v_ok else 'MISSING', rec.get('exe_sha8'),
                rec.get('run_rc'), rec.get('run_out')))
        irs = [c for c in res['cases'] if c['mode'] == 'ir']
        if len(irs) == 2 and irs[0].get('exe_sha8') != irs[1].get('exe_sha8'):
            bad.append('IR compile not deterministic: %s vs %s' % (
                irs[0].get('exe_sha8'), irs[1].get('exe_sha8')))
        res['verdict'] = 'PASS' if not bad else 'FAIL'
        res['errors'] = bad
        print('VERDICT: %s' % res['verdict'])
        if a.json:
            open(a.json, 'w', encoding='utf-8').write(json.dumps(res, ensure_ascii=False, indent=1))
        return 0 if not bad else 1
    finally:
        shutil.rmtree(wd, ignore_errors=True)


if __name__ == '__main__':
    sys.exit(main())
