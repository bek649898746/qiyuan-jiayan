#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""check_ir_errjoin_multiret.py —— IR 错误联合返回读宽 + 多返回 jmp 判据（R10 ERRJOINRET + MULTIRETJMP）

背景（2026-12-23 虾米 · R10 根治；D3 两后端一致矩阵全量扫描发现的 2 个 DIFF 锚）：
  A. feat_zh_err_transfer_return_ok（R8 引入回归）：R8 删 抽返 的笼统 `IR值长读=1` 设点 时，
     把「错误联合/可空值 变量 作返回值 须 64 位读（保 tag 高32）」形态一并删掉 ⟹ `错误 整 中: 若 (r==1) 返 r;`
     IR 读 32 位（丢 tag），legacy 读 64 位（L18799 判据 `节长标 && (错联查名||变量可空值)`）。
     修：按 legacy 同一判据 精确设 `IR值长读=1`（源>=值基 && 值表存==1 && 子0 节长标 && 错联/可空）。
  B. feat_zh_multiret151_combo_ok（pre-existing）：`返回(a,b)`（节值表==9001）由 legacy 直发打包
     （不进 45442 的 IR 接管），而 IR 模式统一 jmp 条件（45490：`IR后端==0 || 静默发!=0 || 重跑深>0`）
     把 9001 分支也跳过 ⟹ 少一条 jmp。修：条件加 `|| 节值表[数] == 9001`。

判据（全部通过才 PASS）：
  S1 静态防回退：主源含 R10 ERRJOINRET 标注 + `|| 节值表[数] == 9001) && !(数 == 末返节 && 本函有调))` jmp 条件 (R4 补 末返节 守卫)
  B1 错误联合返回（最小）legacy vs IR `-c` 逐字节相同
  B2 多返回打包（最小）legacy vs IR `-c` 逐字节相同
  B3/B4 D3 两锚 feat_zh_err_transfer_return_ok / feat_zh_multiret151_combo_ok legacy vs IR 逐字节相同
  F1 `check_ir_owns_codegen.py` 16 条全绿 · F2 `check_ir_forms.py` 25/25 形态族逐字节一致

用法：python scripts\\check_ir_errjoin_multiret.py [--cc qcc_zh_v2.exe]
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

CASES = [
    ('B1_errjoin_ret', r'''错误 整 叶(整 k) { 若 (k < 0) 错 1; 返 k * 2; }
错误 整 中(整 k) { 错误 整 r = 叶(k); 若 (r == 1) 返 r; 若 (r == 2) 返 r; 返 7; }
错误 整 上(整 k) { 尝试 中(k); 返 0; }
'''),
    ('B2_multiret', r'''长 长 对(整 x) { 返回(x, x * 2); }
整 用(整 v) { 整 a = 0; 整 b = 0; 解构(a, b) = 对(v); 返 a + b; }
'''),
]

ANCHORS = ['feat_zh_err_transfer_return_ok.c', 'feat_zh_multiret151_combo_ok.c']


def sha(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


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
    print('  IR 错误联合返回读宽 + 多返回 jmp 判据（R10 ERRJOINRET + MULTIRETJMP）')
    print(f'  编译器: {exe}')
    print('=' * 74)

    src = open(MAIN, encoding='utf-8').read()
    ok_s = ('R10 ERRJOINRET' in src and '|| 节值表[数] == 9001) && !(数 == 末返节 && 本函有调)) { 相对跳转' in src)
    if not ok_s:
        bad += 1
    print('%-4s %-24s %s' % ('PASS' if ok_s else 'FAIL', 'S1_两修标注',
                             '抽返 错联/可空 64 位读 + 9001 jmp 条件' if ok_s else '未找到 R10 标注或 jmp 条件'))

    tmp = tempfile.mkdtemp(prefix='irerrjoin_', dir=os.environ.get('TEMP'))
    jobs = [(name, os.path.join(tmp, name + '.c'), body, False) for name, body in CASES]
    for nm in ANCHORS:
        jobs.append((nm[:-2], os.path.join(ROOT, 'scripts', nm), None, True))
    for name, p, body, is_file in jobs:
        if not is_file:
            with open(p, 'w', encoding='utf-8', newline='\n') as f:
                f.write(body)
        elif not os.path.exists(p):
            print('SKIP %-24s 锚缺失' % name)
            continue
        lo = os.path.join(tmp, name + '.lg.o')
        io_ = os.path.join(tmp, name + '.ir.o')
        r1, o1 = run_cc(exe, [p, '-c', '-o', lo])
        r2, o2 = run_cc(exe, [p, '-c', '-o', io_], {_QCGEN: 'ir'})
        if r1 != 0 or r2 != 0:
            bad += 1
            print('FAIL %-24s 编译失败 lg=%d ir=%d  %s' % (name, r1, r2, (o2 or o1)[:120]))
            continue
        h1, h2 = sha(lo), sha(io_)
        ok = h1 == h2
        if not ok:
            bad += 1
        print('%-4s %-24s LG=%s IR=%s' % ('PASS' if ok else 'FAIL', name, h1[:12], h2[:12]))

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
        print('[通过 PASS] IR 错误联合返回读宽 + 多返回 jmp 判据全绿（S1/B1..B4/F1/F2）')
        return 0
    print(f'[FAIL] 失败 {bad} 项')
    return 1


if __name__ == '__main__':
    sys.exit(main())
