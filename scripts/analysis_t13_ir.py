#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""analysis_t13_ir.py — 学术落地套 T13 · 量 L1 IR 完成度 (只读; 不改甲言源码)

  1. 静态: `srclib_jiayan/qcc_zh.jy` 中 `IR发节点` / `IR后端查` / `SSA` / `支配` / `Phi` / `后支配` / `基本块` 文本计数 (口径同 D1609);
  2. irboot 固定点: build/irboot/ir_v1..v3.exe sha256 前 8;
  3. 行为 (6 bench): legacy vs IR (qcc_codegen.ENV_VAR='ir') 两路
       - `-o` 编译 rc & 运行 stdout/rc 是否一致 (语义 parity)
       - `-c` .o sha256 是否逐字节相同 (字节 parity)
       - `QCC_IR_STATS=1` 时 `[IR-STATS]` 行汇总 (muted / replay 字节计数)
用法: python -X utf8 scripts/analysis_t13_ir.py --cc qcc_zh_seed.exe [--json out.json]
"""
import argparse, hashlib, json, os, re, shutil, subprocess, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from qcc_codegen import ENV_VAR as _QCGEN
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BENCH = ['loopsum', 'bitops', 'frames', 'ptrchain', 'bigbench', 'calls']

def sha8(p):
    return hashlib.sha256(open(p, 'rb').read()).hexdigest()[:8]

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default='qcc_zh_seed.exe')
    ap.add_argument('--json', default='')
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(ROOT, a.cc)
    if not os.path.exists(cc):
        print('[环境] 缺 cc', cc); return 2
    src = open(os.path.join(ROOT, 'srclib_jiayan', 'qcc_zh.jy'), encoding='utf-8', errors='replace').read()
    res = {'cc_sha8': sha8(cc), 'static_text_counts': {}}
    for k in ['IR发节点', 'IR后端查', 'SSA', '支配', 'Phi', '后支配', '基本块']:
        res['static_text_counts'][k] = src.count(k)
    print('静态文本计数:', res['static_text_counts'])
    ib = os.path.join(ROOT, 'build', 'irboot')
    res['irboot'] = {}
    for n in ['ir_v1.exe', 'ir_v2.exe', 'ir_v3.exe']:
        p = os.path.join(ib, n)
        res['irboot'][n] = sha8(p) if os.path.exists(p) else 'MISSING'
    print('irboot:', res['irboot'])
    env0 = dict(os.environ)
    for k in list(env0):
        if k.startswith('QCC_'): env0.pop(k, None)
    env0['QCC_RT_PATH'] = os.path.join(ROOT, 'srclib', 'qcc_rt.c')
    envir = dict(env0); envir[_QCGEN] = 'ir'
    wd = tempfile.mkdtemp(prefix='qcc_t13_')
    res['bench'] = {}
    try:
        for b in BENCH:
            csrc = os.path.join(ROOT, 'bench', b + '.c')
            rec = {}
            outs = {}
            for mode, env in [('legacy', env0), ('ir', envir)]:
                exe = os.path.join(wd, b + '.' + mode + '.exe')
                e2 = dict(env); e2['QCC_IR_STATS'] = '1'
                r = subprocess.run([cc, csrc, '-o', exe], cwd=ROOT, env=e2, capture_output=True, timeout=120)
                msg = ((r.stdout or b'') + (r.stderr or b'')).decode('utf-8', 'replace')
                st = re.findall(r'\[IR-STATS\][^\n]*', msg)
                rec[mode + '_rc'] = r.returncode
                rec[mode + '_stats_lines'] = len(st)
                ms = re.findall(r'muted=(\d+) replay=(\d+)', msg)
                rec[mode + '_muted_sum'] = sum(int(x[0]) for x in ms)
                rec[mode + '_replay_sum'] = sum(int(x[1]) for x in ms)
                rec[mode + '_fn_stats'] = len(ms)
                if r.returncode == 0 and os.path.exists(exe):
                    try:
                        rr = subprocess.run([exe], capture_output=True, timeout=5)
                        outs[mode] = (rr.returncode, rr.stdout.decode('utf-8', 'replace'))
                    except subprocess.TimeoutExpired:
                        outs[mode] = ('TIMEOUT', '')
                        rec[mode + '_run_timeout'] = True
                else:
                    outs[mode] = None
                oo = os.path.join(wd, b + '.' + mode + '.o')
                r2 = subprocess.run([cc, csrc, '-c', '-o', oo], cwd=ROOT, env=env, capture_output=True, timeout=120)
                rec[mode + '_o_rc'] = r2.returncode
                rec[mode + '_o_sha'] = sha8(oo) if r2.returncode == 0 and os.path.exists(oo) else None
            rec['run_parity'] = (outs.get('legacy') is not None and outs.get('legacy') == outs.get('ir'))
            rec['o_byte_parity'] = (rec.get('legacy_o_sha') is not None and rec.get('legacy_o_sha') == rec.get('ir_o_sha'))
            res['bench'][b] = rec
            print('%-8s legacy_rc=%s ir_rc=%s run_parity=%s o_parity=%s ir_o_rc=%s stats_lines=%s' % (
                b, rec['legacy_rc'], rec['ir_rc'], rec['run_parity'], rec['o_byte_parity'], rec['ir_o_rc'], rec['ir_stats_lines']))
        n = len(res['bench'])
        res['summary'] = {
            'n': n,
            'ir_compile_ok': sum(1 for v in res['bench'].values() if v.get('ir_rc') == 0),
            'run_parity': sum(1 for v in res['bench'].values() if v.get('run_parity')),
            'o_byte_parity': sum(1 for v in res['bench'].values() if v.get('o_byte_parity')),
            'ir_same_sha_as_legacy': sum(1 for v in res['bench'].values() if v.get('ir_o_sha') == v.get('legacy_o_sha')),
        }
        print('summary:', res['summary'])
        if a.json:
            open(a.json, 'w', encoding='utf-8').write(json.dumps(res, ensure_ascii=False, indent=1))
            print('json:', a.json)
    finally:
        shutil.rmtree(wd, ignore_errors=True)
    return 0

if __name__ == '__main__':
    sys.exit(main())
