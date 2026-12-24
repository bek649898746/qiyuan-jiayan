#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""check_asm_s_size —— C 判据：`-S` → asm_zh 体积应为直编同级（.text 5.0× → 1.0×）

背景（施工单 §3-C · 2026-12-22）：`-S` 文本原保留全部运行库函数（`裁可()` 对 `汇编名[0]`/`元开` 返 0），
经 opt_zh → asm_zh 后 hello `.text` 20,480 → 102,400 B（5.0×），peep exe 111,104 B（直编 29,184 B）。
根治：-S 也走 DCE（被剪函数 文本/元数据 在 汇发/汇发浮 以 `!剪本函` 同步抑制；循环元记录 同门）。

断言（默认 hello.c，可加 --src calls.c）：
  1. off / peep(-S --no-meta) / optfull(-S 带元数据) 三者 exe 运行输出一致（直编对照）；
  2. opt_zh 对 -S 文本不报错（含元数据良构校验）；
  3. peep / optfull 的 exe 体积 <= off * 1.10（且 opt_zh 不拒绝）。

用法: python -X utf8 scripts/check_asm_s_size.py [--cc qcc_zh_v1.exe] [--src bench/hello.c]
退出码: 0 = PASS / 1 = RED
"""
import argparse
import os
import shutil
import subprocess
import sys
import tempfile

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from qcc_codegen import ENV_VAR as _QCGEN  # noqa: E402

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OPT = os.path.join(REPO, 'opt_zh.exe')
ASM = os.path.join(REPO, 'asm_zh.exe')


def build(cc, src, state, w, env):
    base = os.path.splitext(os.path.basename(src))[0]
    out = os.path.join(w, base + '_' + state + '.exe')
    if state == 'off':
        r = subprocess.run([cc, src, '-o', out], capture_output=True, env=env, timeout=300)
        if r.returncode != 0:
            raise SystemExit('off compile fail: %s' % ((r.stderr or b'')[:300]))
        return out
    d = os.path.join(w, base + '_' + state)
    os.makedirs(d, exist_ok=True)
    cmd = [cc, '-S'] + (['--no-meta'] if state == 'peep' else []) + [src]
    r = subprocess.run(cmd, cwd=d, capture_output=True, env=env, timeout=300)
    if r.returncode != 0:
        raise SystemExit('%s qcc -S fail: %s' % (state, ((r.stdout or b'') + (r.stderr or b''))[:400]))
    if not os.path.exists(os.path.join(d, 'a.exe.asm')):
        raise SystemExit('%s qcc -S: a.exe.asm not produced' % state)
    r = subprocess.run([OPT, 'a.exe.asm', '-o', 'o.asm'] + (['--peep-only'] if state == 'peep' else []),
                       cwd=d, capture_output=True, env=env, timeout=300)
    if r.returncode != 0:
        raise SystemExit('%s opt_zh fail rc=%d: %s' % (state, r.returncode,
                         ((r.stdout or b'') + (r.stderr or b'')).decode('utf-8', 'replace')[:400]))
    r = subprocess.run([ASM, 'o.asm', '-o', out], cwd=d, capture_output=True, env=env, timeout=300)
    if r.returncode != 0:
        raise SystemExit('%s asm_zh fail: %s' % (state, ((r.stdout or b'') + (r.stderr or b''))[:400]))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(REPO, 'qcc_zh_v1.exe'))
    ap.add_argument('--src', action='append', default=None)
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(REPO, a.cc)
    for p in (cc, OPT, ASM):
        if not os.path.exists(p):
            print('[RED] 缺文件: %s' % p)
            return 1
    srcs = a.src or ['bench/hello.c']
    env = dict(os.environ)
    env['QCC_RT_PATH'] = os.path.join(REPO, 'srclib', 'qcc_rt.c')
    for k in (_QCGEN, 'QCC_TEST_BIN', 'QCC_DBG_TIME'):
        env.pop(k, None)
    tmp = tempfile.mkdtemp(prefix='chk_asms_size_')
    bad = []
    try:
        for src in srcs:
            sp = src if os.path.isabs(src) else os.path.join(REPO, src)
            if not os.path.exists(sp):
                bad.append('缺源: %s' % sp); continue
            try:
                exes = {st: build(cc, sp, st, tmp, env) for st in ('off', 'peep', 'optfull')}
            except SystemExit as ex:
                bad.append(str(ex)); continue
            outs = {}
            for st, e in exes.items():
                rr = subprocess.run([e], capture_output=True, timeout=180)
                outs[st] = ((rr.returncode, (rr.stdout or b'').strip()))
            if not (outs['off'][0] == outs['peep'][0] == outs['optfull'][0] == 0) or not (
                    outs['off'][1] == outs['peep'][1] == outs['optfull'][1]):
                bad.append('%s 运行输出不一致: off=%r peep=%r optfull=%r' % (src, outs['off'], outs['peep'], outs['optfull']))
                continue
            sz = {st: os.path.getsize(exes[st]) for st in exes}
            print('%-16s off=%d peep=%d optfull=%d bytes out=%r' % (
                os.path.basename(sp), sz['off'], sz['peep'], sz['optfull'], outs['off'][1][:40]))
            for st in ('peep', 'optfull'):
                if sz[st] > sz['off'] * 1.10:
                    bad.append('%s: %s 体积 %d > off %d * 1.10（-S 文本未按直编同级裁剪）' % (
                        os.path.basename(sp), st, sz[st], sz['off']))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    if bad:
        for b in bad:
            print('[RED] ' + b)
        print('== -S→asm_zh 体积判据: RED（%d 项）==' % len(bad))
        return 1
    print('== -S→asm_zh 体积判据: PASS（peep/optfull exe <= off*1.10，输出一致，元数据良构）==')
    return 0


if __name__ == '__main__':
    sys.exit(main())
