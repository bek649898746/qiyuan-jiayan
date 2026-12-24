# -*- coding: utf-8 -*-
"""check_opt_peepholes17.py — G3.1 优化器 17 类窥孔存量清点闸（2026-12-20 · 虾米）

默认（静态）：
  - 从 `srclib/opt_zh.jy` 的收尾打印行提取 17 个分类字段，断言与清单完全一致（无缺/无多/无重）；
  - 断言每类的映射判据脚本存在（manual/opt17清点.md 同表）；
  - 断言 17 类的独立开关（--no-1..8/9/11/12b/13/16/17、--no-dce/--no-cross）在 opt_zh.jy 中可解析。
--run（--cc <exe>）：实际运行映射判据（check_opt_switches/deadzone/imm_store_fold/meta_consume/real_e2e/lsp），
  全过 → exit 0；check_opt_class12_accounting 口径已于 2026-12-23 (R12) 更新并转 PASS
  （A/B 固定拆分提交对；C/D 当前产物零收益；E --no-12b 归零；见 manual/opt17清点.md §二），
  现纳入正式把关（FAIL 计入 errs）。
"""
import argparse
import io
import os
import re
import subprocess
import sys

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

# 17 类（与 opt_zh.jy L2590 收尾打印字段一一对应）
CLASSES = [
    ('栈spill', '--no-1', 'check_opt_switches.py'),
    ('栈合并', '--no-2', 'check_opt_switches.py'),
    ('抵消对', '--no-3', 'check_opt_switches.py'),
    ('不可达', '--no-4', 'check_opt_switches.py'),
    ('复制传播', '--no-5', 'check_opt_switches.py'),
    ('跳落到下一行', '--no-6', 'check_opt_switches.py'),
    ('帧栈存取同址', '--no-7', 'check_opt_switches.py'),
    ('死值写覆盖', '--no-8', 'check_opt_switches.py'),
    ('零栈调整', '--no-9', 'check_opt_switches.py'),
    ('G-DCE', '--no-dce', 'check_opt_meta_consume.py'),
    ('比较分支融合', '--no-11', 'check_opt_meta_consume.py'),
    ('算术立即融合', None, 'check_opt_meta_consume.py'),
    ('算术立即寄存器形态', '--no-12b', 'check_opt_real_e2e.py'),
    ('跨块转发', '--no-cross', 'check_opt_real_e2e.py'),
    ('压栈回读', '--no-13', 'check_opt_real_e2e.py'),
    ('立即缩短', '--no-16', 'check_small_imm_guard.py'),
    ('立即直存', '--no-17', 'check_imm_store_fold.py'),
]
RUN_GATES = [
    'check_opt_switches.py',
    'check_opt_deadzone.py',
    'check_imm_store_fold.py',
    'check_opt_meta_consume.py',
    'check_opt_real_e2e.py',
    'check_opt_lsp.py',
]


def static_check():
    errs = []
    src = io.open(os.path.join(ROOT, 'srclib', 'opt_zh.jy'), encoding='utf-8').read()
    lines = src.splitlines()
    tail = ''
    for l in lines:
        if '优化 %d 处 [栈spill' in l:
            tail = l
            break
    if not tail:
        return ['opt_zh.jy 收尾打印行（优化 %d 处 [栈spill ...）未找到']
    # 字段段: [ ... ]
    seg = tail[tail.find('[') + 1:tail.find(']')]
    names = []
    # 形如 栈spill %d / 栈合并 %d / ... / 立即直存 %d(拆 %d)
    for part in seg.split('/'):
        part = part.strip()
        if not part:
            continue
        part = re.sub(r'\s*%d.*$', '', part).strip()
        part = part.replace('不可达 跳转', '不可达')
        if part:
            names.append(part)
    want = [c[0] for c in CLASSES]
    if len(names) != 17:
        errs.append('收尾打印 17 类字段数=%d: %r' % (len(names), names))
    if sorted(names) != sorted(want):
        errs.append('17 类集合不一致: 提取=%r 清单=%r' % (names, want))
    for nm, sw, script in CLASSES:
        if not os.path.exists(os.path.join(HERE, script)):
            errs.append('类 %s 的映射判据脚本缺失: %s' % (nm, script))
        if sw and sw not in src:
            errs.append('类 %s 的独立开关 %s 在 opt_zh.jy 中未找到' % (nm, sw))
    # 17 类之外的 pass 断言存在
    for extra in ('死区', 'LSP', '跨块转发', '压栈回读'):
        if extra not in src:
            errs.append('额外 pass 标记缺失: %s' % extra)
    return errs


def run_gates(cc):
    errs = []
    for script in RUN_GATES:
        cmd = [sys.executable, '-X', 'utf8', os.path.join(HERE, script), '--cc', cc]
        r = subprocess.run(cmd, cwd=ROOT, capture_output=True)
        txt = ((r.stdout or b'') + (r.stderr or b'')).decode('utf-8', 'replace')
        tail = '\n'.join(txt.strip().splitlines()[-2:])
        status = 'PASS' if r.returncode == 0 else 'FAIL'
        print('[%s] %-28s %s' % (status, script, tail.replace('\n', ' | ')[:180]))
        if r.returncode != 0:
            errs.append('%s rc=%d' % (script, r.returncode))
    # R12（2026-12-23）：口径已更新（A/B 固定拆分提交对；C/D 当前产物零收益；E --no-12b 归零）⟹ 纳入正式把关
    r = subprocess.run([sys.executable, '-X', 'utf8', os.path.join(HERE, 'check_opt_class12_accounting.py'),
                        '--cc', cc], cwd=ROOT, capture_output=True)
    txt = ((r.stdout or b'') + (r.stderr or b'')).decode('utf-8', 'replace')
    tail = '\n'.join(txt.strip().splitlines()[-2:])
    print('[%s] %-28s %s' % ('PASS' if r.returncode == 0 else 'FAIL', 'check_opt_class12_accounting.py',
                             tail.replace('\n', ' | ')[:180]))
    if r.returncode != 0:
        errs.append('check_opt_class12_accounting.py rc=%d' % r.returncode)
    return errs


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--run', action='store_true')
    ap.add_argument('--cc', default='qcc_zh_v2.exe')
    a = ap.parse_args(argv)
    errs = static_check()
    if errs:
        print('OPT17 FAIL (static): %d' % len(errs))
        for e in errs:
            print('  - ' + e)
        return 1
    print('OPT17 STATIC PASS classes=17 (name/switch/criterion-script all matched)')
    if a.run:
        e2 = run_gates(a.cc)
        if e2:
            print('OPT17 RUN FAIL: %r' % e2)
            return 1
        print('OPT17 RUN PASS (6 mapped gates + class12_accounting)')
    return 0


if __name__ == '__main__':
    sys.exit(main())
