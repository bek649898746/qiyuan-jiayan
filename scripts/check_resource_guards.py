#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""check_resource_guards.py —— 资源护栏判据（D7：静默丢弃 → 确定性响亮拒绝）

背景（复盘 2026-12-22 D7 · 根治 2026-12-23）：
  a) `细化 整(低,高) 名=初值;` 建独立类型条目 原 `若 (类型数 < 4096) { ... }` 无 否 ⟹ 满 4096 时
     **静默跳过登记**（rc=0，约束/区间侧表丢失）；现改为 `若 (类型数 >= 4096) 原得("类型表 类型数", 4096);`（A5001）。
  b) 词法侧 条件栈 64 层 原 `若 (条件计数 < 64) { ... }` 无 否 ⟹ 与 包含侧（原得 "预处理条件栈 条件计数", 64）
     口径一致：补同款 `否 原得(...)`（不可达防御 —— 前置 pass 实退一位/缓卯 各自 64 护栏先拦，本判据以包含侧 65 层为正例对照）。

本判据（真编译 · 正控 + 负控）：
  1. 细化 类型表溢出：4023 个 struct + 60 条函数内 `细化`（类型数 4075+60 越 4096）⟹ rc≠0 且 A5001 且点名 类型表；
  2. 细化 正控：4023 struct + 20 细化（4095 未满）⟹ rc==0；
  3. `#if 1` 65 层 ⟹ rc≠0 且 A5001（预处理条件栈 64 层 护栏，含 64 正控 rc==0）。

用法: python -X utf8 scripts/check_resource_guards.py [--cc qcc_zh_seed.exe]
退出码: 0 = PASS / 1 = FAIL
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


def run(cc, cwd, src, out):
    env = dict(os.environ)
    env['QCC_RT_PATH'] = os.path.join(REPO, 'srclib', 'qcc_rt.c')
    for k in (_QCGEN, 'QCC_TEST_BIN'):
        env.pop(k, None)
    r = subprocess.run([cc, src, '-c', '-o', out], cwd=cwd, env=env, capture_output=True, timeout=300)
    txt = ((r.stdout or b'') + (r.stderr or b'')).decode('utf-8', 'replace')
    return r.returncode, txt


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default='qcc_zh_seed.exe')
    a = ap.parse_args()
    cc = os.path.abspath(a.cc)
    if not os.path.exists(cc):
        print('[RED] 缺编译器: %s' % cc)
        return 1
    w = tempfile.mkdtemp(prefix='chk_resguard_')
    bad = []
    try:
        def probe(name, src, want_rc, want_err=None):
            p = os.path.join(w, name + '.c')
            open(p, 'w', encoding='utf-8', newline='\n').write(src)
            rc, txt = run(cc, w, p, os.path.join(w, name + '.o'))
            ok = (rc == 0) if want_rc == 0 else (rc != 0)
            if ok and want_err is not None:
                ok = ('A5001' in txt) and (want_err in txt)
            print('%-26s rc=%d  %s  %s' % (name, rc, 'OK' if ok else '★FAIL',
                                            txt.replace('\n', ' | ')[:160]))
            if not ok:
                bad.append('%s: want_rc=%s want_err=%s got rc=%d %s' % (name, want_rc, want_err, rc, txt[:200]))

        def fine_src(N, M):
            L = ['struct S%d { int a; };' % i for i in range(N)]
            L.append('int main(void){')
            for i in range(M):
                L.append('细化 整(0, 10) v%d = 1;' % i)
            L.append('return 0;}')
            return '\n'.join(L) + '\n'

        probe('细化溢出(4023+60)', fine_src(4023, 60), 1, '类型表')
        probe('细化正控(4023+20)', fine_src(4023, 20), 0)
        probe('条件栈65层', '#if 1\n' * 65 + 'int main(void){return 0;}\n' + '#endif\n' * 65, 1, '条件')
        probe('条件栈64层正控', '#if 1\n' * 64 + 'int main(void){return 0;}\n' + '#endif\n' * 64, 0)
    finally:
        shutil.rmtree(w, ignore_errors=True)
    if bad:
        print('[RED] 资源护栏判据:')
        for b in bad:
            print('  - ' + b)
        return 1
    print('== 资源护栏判据: PASS（细化 类型表 4096 响亮拒绝 + 正控 · 条件栈 64 响亮拒绝 + 正控）==')
    return 0


if __name__ == '__main__':
    sys.exit(main())
