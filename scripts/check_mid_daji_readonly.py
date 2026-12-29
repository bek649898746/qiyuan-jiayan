#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""check_mid_daji_readonly —— `达集` 只读登记：确认只作表形参考、不作 AA NoAlias（批次 2 · IR-5 · 2026-12-30 虾米）。

红线 12：「`达集` 边 100% 来自 restrict ⟹ 空表当 NoAlias 是假绿源」；AA 要新数据源三条
（局部变量取址未逃出 / 同帧偏移不相交 / 已知对象尺寸）。本脚本 = 把「达集 只写于 restrict 声明、AA 不读达集」变成机检。

断言：
  D1 声明：`#define 达集容 65536` · `typedef 构 {...} 达集录` · `静 达集录 达集[达集容]` · `静 整 *达集头`。
  D2 唯一写点：达集 族 写（`达集[..].字段 =` / `达集头[..] =` / `达集数++`）只 1 行；该行 在 `块()` 函数体内。
  D3 restrict-only：`块()` 函数体 含 写点 前置 判据 `限止命中 && 词型表[词位] == 赋号`（达集边 100% 来自 restrict 声明）。
  D4 AA 不读：M7 AA 函数（中端aa槽基/中端aa限参/中端aa反查/中端aa对象/中端aa写对象）函数体 0 处 `达集`；
     且 所有 `中端*` 函数 函数体 0 处 `达集`（中端/AA 全族 不消费 达集）。
  D5 只作表形参考：`转储()` 函数体 含 `达[%d] 源变=` dump（只读 dump）。
  D6 可重入：`终子()` 函数体 含 `达集数 = 0` 与 `达集头` 复位。
  D7 运行时（非 --static-only）：restrict 探针 (`int *restrict p = &x;`) QCC_DUMP=ir 有 `  达[0] 源变=` 行；
     非 restrict 探针 同 dump 无 `  达[` 行（⟹ 达集只由 restrict 产生，空表 不是「无别名证明」）。

用法: python -X utf8 scripts/check_mid_daji_readonly.py [--cc qcc_zh_seed.exe] [--static-only]
退出码: 0 = PASS / 1 = RED / 2 = 环境缺
"""
import argparse
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(REPO, 'srclib_jiayan', 'qcc_zh.jy')
FUNC_RE = re.compile(r'^静\s+\S+\s+([\u4e00-\u9fffA-Za-z0-9_]+)\s*\(')
P_RESTRICT = 'int main(void){ int x=1; int *restrict p = &x; *p = 2; return x-2; }\n'
P_PLAIN = 'int main(void){ int x=1; int *p = &x; *p = 2; return x-2; }\n'


def find_func(lines, name):
    pat = re.compile(r'^静\s+\S+\s+' + re.escape(name) + r'\s*\(')
    for i, l in enumerate(lines):
        code = l.split('/*')[0]
        if pat.match(l) and ('{' in code):
            for j in range(i + 1, len(lines)):
                if lines[j].rstrip() == '}':
                    return i, j
            return i, len(lines) - 1
    return None, None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(REPO, 'qcc_zh_seed.exe'))
    ap.add_argument('--static-only', action='store_true')
    a = ap.parse_args()
    if not os.path.exists(SRC):
        print('[环境] 主源缺: %s' % SRC)
        return 2
    lines = io.open(SRC, encoding='utf-8').read().splitlines()
    text = '\n'.join(lines)
    fails = []

    # ---- D1 声明
    for pat, nm in [(r'#define\s+达集容\s+65536', '达集容'),
                    (r'typedef\s+构\s*\{[^}]*\}\s*达集录\s*;', '达集录'),
                    (r'静\s+达集录\s+达集\s*\[', '达集数组'),
                    (r'静\s+整\s+\*?\s*达集头', '达集头')]:
        if not re.search(pat, text):
            fails.append('D1 声明缺: %s (%s)' % (nm, pat))
    print('[D1] 声明 达集容/达集录/达集[]/达集头: %s' % ('PASS' if not fails else 'FAIL'))

    # ---- D2 唯一写点
    write_pat = re.compile(r'(达集\s*\[[^\]]*\]\s*\.[\u4e00-\u9fffA-Za-z0-9_]+\s*=(?!=))'
                           r'|(达集头\s*\[[^\]]*\]\s*=(?!=))|(达集数\s*\+\+)')
    wlines = []
    for i, l in enumerate(lines):
        s = l.strip()
        if s.startswith('/*') or s.startswith('*') or s.startswith('//'):
            continue
        if write_pat.search(l):
            wlines.append(i + 1)
    ok2 = (len(wlines) == 1)
    if not ok2:
        fails.append('D2 达集族 写点 行数=%d (期望 1): %s' % (len(wlines), wlines[:6]))
    print('[D2] 达集 写点 行数=%d 行号=%s' % (len(wlines), wlines))

    # ---- D3 写点 在 块() 且 前置 restrict 判据
    bi, bj = find_func(lines, '块')
    if bi is None:
        fails.append('D3 找不到 块() 函数')
    else:
        if wlines and not (bi + 1 <= wlines[0] <= bj + 1):
            fails.append('D3 达集 写点 L%d 不在 块() (L%d-%d)' % (wlines[0], bi + 1, bj + 1))
        body = '\n'.join(lines[bi:bj + 1])
        if '限止命中 && 词型表[词位] == 赋号' not in body:
            fails.append('D3 块() 内 未见 写点 前置 restrict 判据 `限止命中 && 词型表[词位] == 赋号`')
    print('[D3] 写点 ∈ 块() 且 前置 restrict 判据: %s' % ('PASS' if not any(f.startswith('D3') for f in fails) else 'FAIL'))

    # ---- D4 AA / 中端 函数体 0 处 达集
    cur = None
    daji_in_mid = []
    for i, l in enumerate(lines):
        m = FUNC_RE.match(l)
        if m:
            cur = m.group(1)
        if '达集' in l and cur and cur.startswith('中端'):
            daji_in_mid.append((i + 1, cur))
    aa_bad = []
    for nm in ['中端aa槽基', '中端aa限参', '中端aa反查', '中端aa对象', '中端aa写对象']:
        fi, fj = find_func(lines, nm)
        if fi is None:
            fails.append('D4 找不到 AA 函数 %s' % nm)
            continue
        if '达集' in '\n'.join(lines[fi:fj + 1]):
            aa_bad.append(nm)
    if daji_in_mid:
        fails.append('D4 中端* 函数体 出现 达集: %s' % daji_in_mid[:5])
    if aa_bad:
        fails.append('D4 AA 函数体 引用 达集: %s' % aa_bad)
    print('[D4] AA/中端 函数体 达集引用=0 (中端族 %d 处, AA 5 函数 0 处): %s' % (
        len(daji_in_mid), 'PASS' if not daji_in_mid and not aa_bad else 'FAIL'))

    # ---- D5 转储 只读 dump
    di, dj = find_func(lines, '转储')
    ok5 = (di is not None and '达[%d] 源变=' in '\n'.join(lines[di:dj + 1]))
    if not ok5:
        fails.append('D5 转储() 未见 达集 dump 行')
    print('[D5] 转储() 只读 dump: %s' % ('PASS' if ok5 else 'FAIL'))

    # ---- D6 终子 复位
    zi, zj = find_func(lines, '终子')
    zb = '\n'.join(lines[zi:zj + 1]) if zi is not None else ''
    ok6 = ('达集数 = 0' in zb) and ('达集头' in zb)
    if not ok6:
        fails.append('D6 终子() 无 达集数=0 / 达集头 复位')
    print('[D6] 终子() 复位 达集数/达集头: %s' % ('PASS' if ok6 else 'FAIL'))

    # ---- D7 运行时
    if not a.static_only:
        cc = a.cc if os.path.isabs(a.cc) else os.path.join(REPO, a.cc)
        if not os.path.exists(cc):
            print('[环境] 编译器缺: %s' % cc)
            return 2
        wd = tempfile.mkdtemp(prefix='_daji_')
        env = dict(os.environ)
        for k in ('QCC_CODEGEN', 'QCC_TEST_BIN', 'QCC_IR_STATS'):
            env.pop(k, None)
        env['QCC_DUMP'] = 'ir'

        def run_probe(src_txt, tag):
            sp = os.path.join(wd, tag + '.c')
            ep = os.path.join(wd, tag + '.exe')
            io.open(sp, 'w', encoding='ascii', newline='\n').write(src_txt)
            rr = subprocess.run([cc, sp, '-o', ep], cwd=REPO, env=env, capture_output=True, timeout=60)
            err = (rr.stderr or b'').decode('utf-8', 'replace')
            return rr.returncode, err

        rc1, e1 = run_probe(P_RESTRICT, 'p_restrict')
        rc2, e2 = run_probe(P_PLAIN, 'p_plain')
        has1 = [l.strip() for l in e1.splitlines() if re.match(r'^\s+达\[\d+\]\s+源变=', l)]
        has2 = [l.strip() for l in e2.splitlines() if re.match(r'^\s+达\[\d+\]\s+源变=', l)]
        ok7 = (rc1 == 0 and rc2 == 0 and len(has1) >= 1 and len(has2) == 0)
        if not ok7:
            fails.append('D7 运行时: rc=(%s,%s) restrict达=%d plain达=%d' % (rc1, rc2, len(has1), len(has2)))
        print('[D7] 运行时: restrict 探针 达集行=%d (%s) · 非restrict 探针 达集行=%d  %s' % (
            len(has1), (has1[:1] or ['-'])[0], len(has2), 'PASS' if ok7 else 'FAIL'))
        shutil.rmtree(wd, ignore_errors=True)

    if fails:
        print('[FAIL] 达集 只读登记 不成立:')
        for f in fails:
            print('   - ' + f)
        return 1
    print('[PASS] 达集 只读登记: 写点仅 restrict 声明 1 处（块()）· AA/中端 零引用 · dump 只读 · 终子复位 · 运行时 仅 restrict 产生边')
    return 0


if __name__ == '__main__':
    sys.exit(main())
