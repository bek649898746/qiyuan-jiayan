#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""check_opt_indirect_call_class —— 优化器「间接调用 `调` 归类」判据（2026-12-23 虾米）。

背景（长期挂账 pre-existing 债）：`srclib/opt_zh.jy` 的 `行用定()` 等共享路径把调用点只认
直接调用族（调用/中调用/调系统/间调用/调64/调帧64/调静64），**漏了间接调用助记符 `调`**
（`调 r10` 等）。后果：
  · `环提核`（LSP / 窥环提）不把 `调` 当调用 ⟹ 环内提升槽到 caller-saved r8/r9，跨间接调用被踩（真错码）；
  · `行用定` 调用点读集当 0、写集漏/读集漏 ⟹ 调用前实参装载被当死写（Gate 4.5 实测 0xC0000005 同根）。
根治：新增单源谓词 `调用名()`（含 `调` + 全部直接调用族），所有 pass 的调用点判定统一走它；
调用点读集改保守全活（`*u=65535`），写集 = caller-saved。

判据：
  1. 静态单源：`调用名()` 定义存在，调用族字面量只在 `调用名` 一处出现（无散落重复清单）；
  2. 行为反证（LSP 跨间接调用）：callee 自身循环（LSP 用 r8/r9）+ caller 经函数指针调用 `调`
     且调用后继续依赖同寄存器 ⟹ 直编 / `-Opt`(peep) / `-OptFull` 三路运行 rc 均 = 参考值 108；
     旧优化器在此探针上 peep/optfull 得 111（错码）。
用法: python -X utf8 scripts/check_opt_indirect_call_class.py [--cc qcc_zh_seed.exe] [--opt opt_zh.exe]
退出码: 0 = PASS / 1 = RED
"""
import argparse
import io
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from qcc_tmp import tmp_dir  # noqa: E402
from qcc_codegen import ENV_VAR as _QCGEN  # noqa: E402

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OPT_SRC = os.path.join(REPO, 'srclib', 'opt_zh.jy')
ASM = os.path.join(REPO, 'asm_zh.exe')

PROBE_C = r'''
int callee(int x) {
    int i; int a = 3; int b = 5;
    for (i = 0; i < x; i++) { a = a + i; b = b ^ a; a = a + b; }
    return a + b;
}
int caller(int (*fp)(int), int n) {
    int i; int s = 0; int t = 1;
    for (i = 0; i < n; i++) { s = s + fp(i + 3); t = t + s; }
    return s + t;
}
int main(void) { return caller(callee, 6) & 255; }
'''
REF_RC = 108

# 调用族字面量 -> 只允许出现的次数（全在 `调用名` 定义体里；`调`/`调64` 另有 2 处特定形态判定：
# 6157 `调` 间接调折、6150 `调64` 形态、6297 `移64 + 调` 折 — 这些是单指令形态，不是散落调用点清单）
FAMILY = {
    '"调"': 3,
    '"调用"': 1,
    '"中调用"': 1,
    '"调系统"': 1,
    '"间调用"': 1,
    '"调64"': 2,
    '"调帧64"': 1,
    '"调静64"': 1,
}


def run(args, cwd=REPO, env=None, timeout=120):
    r = subprocess.run(args, cwd=cwd, env=env, capture_output=True, timeout=timeout)
    return r.returncode, (r.stdout or b'') + (r.stderr or b'')


def static_checks(src):
    ok = True
    lines = src.splitlines()
    if not any(l.startswith('静 整 调用名(') for l in lines):
        print('FAIL static: 调用名() 定义缺失')
        return False
    for lit, want in FAMILY.items():
        n = src.count(lit)
        if n != want:
            print('FAIL static: 字面量 %s 出现 %d 次（期望 %d，调用族应单源在 调用名）' % (lit, n, want))
            ok = False
    # 调用族长链（旧写法）不得残留在 `调用名` 定义体之外
    import re
    body = []
    in_def = False
    for l in lines:
        if l.startswith('静 整 调用名('):
            in_def = True
            continue
        if in_def:
            if l.strip() == '}':
                in_def = False
            continue
        body.append(l)
    rest = '\n'.join(body)
    old_chain = re.compile(r'名同\([^()]+,\s*"调用"\)\s*\|\|\s*名同\([^()]+,\s*"(?:中调用|调系统|间调用|调64|调帧64|调静64)"\)')
    hits = old_chain.findall(rest)
    if hits:
        print('FAIL static: 仍有散落调用族长链 %d 处' % len(hits))
        ok = False
    if ok:
        print('PASS static: 调用名() 单源 · 调用族字面量集中（含间接 `调`）')
    return ok


def behavior_checks(cc, opt, env):
    w = tmp_dir('qcc_indcall')
    p = os.path.join(w, 'probe.c')
    io.open(p, 'w', encoding='utf-8', newline='\n').write(PROBE_C.strip() + '\n')
    ok = True
    # off: 直编
    off_exe = os.path.join(w, 'off.exe')
    rc, out = run([cc, p, '-o', off_exe], cwd=REPO, env=env)
    if rc != 0:
        print('FAIL off compile rc=%d %s' % (rc, out[-200:]))
        return False
    rc_off = subprocess.run([off_exe], capture_output=True, timeout=30).returncode
    print('off    run rc=%d (期望 %d)' % (rc_off, REF_RC))
    if rc_off != REF_RC:
        ok = False
    # peep / optfull: -S → opt_zh → asm_zh
    rc, out = run([cc, '-S', p], cwd=w, env=env)
    asm = os.path.join(w, 'a.exe.asm')
    if rc != 0 or not os.path.exists(asm):
        print('FAIL -S rc=%d %s' % (rc, out[-200:]))
        return False
    for mode, flag in (('peep', ['--peep-only']), ('optfull', [])):
        o_asm = os.path.join(w, 'o_%s.asm' % mode)
        rc1, out1 = run([opt, asm, '-o', o_asm] + flag, cwd=w, env=env)
        if rc1 != 0:
            print('FAIL %s opt rc=%d %s' % (mode, rc1, out1[-200:]))
            ok = False
            continue
        exe = os.path.join(w, '%s.exe' % mode)
        rc2, out2 = run([ASM, o_asm, '-o', exe], cwd=w, env=env)
        if rc2 != 0:
            print('FAIL %s asm rc=%d %s' % (mode, rc2, out2[-200:]))
            ok = False
            continue
        try:
            rr = subprocess.run([exe], capture_output=True, timeout=30).returncode
        except subprocess.TimeoutExpired:
            rr = 'TIMEOUT'
        print('%-6s run rc=%s (期望 %d)' % (mode, rr, REF_RC))
        if rr != REF_RC:
            ok = False
    if ok:
        print('PASS behavior: 含间接调用的环 不被 LSP 提升破坏（三路 rc=%d）' % REF_RC)
    return ok


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(REPO, 'qcc_zh_seed.exe'))
    ap.add_argument('--opt', default=os.path.join(REPO, 'opt_zh.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(REPO, a.cc)
    opt = a.opt if os.path.isabs(a.opt) else os.path.join(REPO, a.opt)
    env = dict(os.environ)
    env['QCC_RT_PATH'] = os.path.join(REPO, 'srclib', 'qcc_rt.c')
    for k in (_QCGEN, 'QCC_TEST_BIN', 'QCC_SSA', 'QCC_RA', 'QCC_DOM', 'QCC_DUMP'):
        env.pop(k, None)
    src = io.open(OPT_SRC, encoding='utf-8').read()
    ok = static_checks(src) & behavior_checks(cc, opt, env)
    print('check_opt_indirect_call_class:', 'PASS' if ok else 'FAIL')
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
