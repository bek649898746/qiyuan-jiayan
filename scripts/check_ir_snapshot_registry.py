#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""check_ir_snapshot_registry —— 红线 5 · IR/Mid 一致性快照表 清单+一致性 判据（批次 2 · IR-1 · 2026-12-30 虾米）。

背景（真先红）：红线 5 原文「11 张快照表一致性」——2026-12-29 三处搜 0 命中
（蓝图只 1 个数 / 主源无名单 / check_mid_* grep 快照 = 0）⟹ 判据不可执行。
本脚本 = 补清单（scripts/ir_snapshot_tables.tsv）之后的机检：

  S1 清单存在：scripts/ir_snapshot_tables.tsv 可读，每行 >=6 列（id/name/symbols/class/reset/note），无重复 name。
  S2 逐表 声明：symbols 每个 都在主源有 `静 ... <sym>` 声明（含 [ 或 * 的全局表）。
  S3 逐表 引用：symbols 每个 在主源 出现 行数 >= 2（有写有读，不是空壳）。
  S4 逐表 复位：该表在 `终子()` 函数体内 有复位语句
       reset=memset ⟹ `内存设置(<sym>, 0, ...`
       reset=zero   ⟹ `<sym>[0] = 0`（或 `内存设置(<sym>, 0, ...`）
       reset=count  ⟹ `<name>数 = 0`（缓冲复用：只清计数，不清缓冲）
  S5 反向覆盖：`终子()` 体内 复位 的 中端/环侧族表（扫描规则见下）集合 R == 清单 name 集合（无漏登、无多登）。
  S6 失效框架：`静 空 变换后(空)` 仍存在 且含 `换代++`（A8 换代失效 不破）。
  S7 运行时一致性（非 --static-only）：`--repeat 2` 编 hello rc=0 且 stderr 含 `[REPEAT]`（复位群 生效）。

用法: python -X utf8 scripts/check_ir_snapshot_registry.py [--cc qcc_zh_seed.exe] [--static-only]
退出码: 0 = PASS / 1 = RED / 2 = 环境缺
"""
import argparse
import io
import os
import re
import subprocess
import sys
import tempfile

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(REPO, 'srclib_jiayan', 'qcc_zh.jy')
TSV = os.path.join(REPO, 'scripts', 'ir_snapshot_tables.tsv')
HELLO = '#include <stdio.h>\nint main(void){ printf("hello\\n"); return 0; }\n'


def load_src():
    t = io.open(SRC, encoding='utf-8').read()
    return t, t.splitlines()


def find_func(lines, pat):
    """返回 (起行idx, 止行idx闭) —— 从匹配行到 下一个 顶格 '}' 行。"""
    for i, l in enumerate(lines):
        if re.search(pat, l):
            for j in range(i + 1, len(lines)):
                if lines[j].rstrip() == '}':
                    return i, j
            return i, len(lines) - 1
    return None, None


def load_tsv():
    rows = []
    if not os.path.exists(TSV):
        return None, ['清单不存在: %s（先红态：红线 5 不可执行）' % TSV]
    bad = []
    seen = set()
    for ln in io.open(TSV, encoding='utf-8').read().splitlines():
        if not ln.strip() or ln.startswith('#'):
            continue
        parts = ln.split('\t')
        if len(parts) < 6:
            bad.append('列数不足(<6): %r' % ln[:80])
            continue
        rid, name, syms, cls, reset, note = [x.strip() for x in parts[:6]]
        if not rid or not name or not syms:
            bad.append('字段空: %r' % ln[:80])
            continue
        if name in seen:
            bad.append('重复 name: %s' % name)
        seen.add(name)
        rows.append({'id': rid, 'name': name, 'syms': [s.strip() for s in syms.split(',') if s.strip()],
                     'cls': cls, 'reset': reset, 'note': note})
    return rows, bad


def decl_ok(lines, sym):
    for l in lines:
        s = l.strip()
        if not s.startswith('静'):
            continue
        if sym not in l:
            continue
        # 声明形态: `静 <type> *<sym>` 或 `静 <type> <sym>[`
        if re.search(r'\*\s*' + re.escape(sym) + r'\b', l) or re.search(re.escape(sym) + r'\s*\[', l):
            return True
    return False


def reset_ok(body, row):
    name, syms, kind = row['name'], row['syms'], row['reset']
    for sym in syms:
        e = re.escape(sym)
        if kind == 'memset':
            if re.search(r'内存设置\s*\(\s*' + e + r'\s*,\s*0\s*,', body):
                return True
        elif kind == 'zero':
            if re.search(e + r'\s*\[\s*0\s*\]\s*=\s*0', body) or re.search(r'内存设置\s*\(\s*' + e + r'\s*,\s*0\s*,', body):
                return True
        elif kind == 'count':
            if re.search(re.escape(name) + r'数\s*=\s*0', body):
                return True
        else:
            if re.search(r'内存设置\s*\(\s*' + e + r'\s*,\s*0\s*,', body):
                return True
    return False


def reverse_set(body, lines):
    """终子() 复位群 反向集 R：
      (a) `内存设置(<X>, 0, ...` —— X 以 中端/环侧/SSAB坏标/逃A标 起头
      (b) `<X>[0] = 0` —— X 以 中端/环侧 起头
      (c) `<N>数 = 0` 计数复位 —— 仅当 N 有 头表声明（`*N头` 或 `N头[`）才算 表（排除 标量计数器 如 中端提同句数）"""
    R = set()
    for m in re.finditer(r'内存设置\s*\(\s*([\u4e00-\u9fffA-Za-z0-9_]+)\s*,\s*0\s*,', body):
        nm = m.group(1)
        if re.match(r'^(中端|环侧|SSAB坏标|逃A标)', nm):
            R.add(nm)
    for m in re.finditer(r'((?:中端|环侧)[\u4e00-\u9fffA-Za-z0-9_]*?)\s*\[\s*0\s*\]\s*=\s*0', body):
        R.add(m.group(1))
    for m in re.finditer(r'((?:中端|环侧)[\u4e00-\u9fffA-Za-z0-9_]*)数\s*=\s*0', body):
        nm = m.group(1)
        if nm.endswith('数'):
            nm = nm[:-1]
        head = nm + '头'
        has_head = any(l.strip().startswith('静') and re.search(r'\*\s*' + re.escape(head) + r'\b', l)
                       or (l.strip().startswith('静') and re.search(re.escape(head) + r'\s*\[', l))
                       for l in lines)
        if has_head:
            R.add(nm)
    return R


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(REPO, 'qcc_zh_seed.exe'))
    ap.add_argument('--static-only', action='store_true')
    a = ap.parse_args()

    if not os.path.exists(SRC):
        print('[RED] 主源缺: %s' % SRC)
        return 2
    _, lines = load_src()
    text = '\n'.join(lines)
    rows, bad = load_tsv()
    # ---- S1
    if rows is None:
        print('[RED] S1 清单缺失 ⟹ 红线 5 仍不可执行: %s' % bad[0])
        return 1
    if bad:
        for b in bad:
            print('[RED] S1 %s' % b)
        return 1
    print('[S1] 清单 %d 张: %s' % (len(rows), ' '.join(r['name'] for r in rows)))

    zi, zj = find_func(lines, r'^静\s+空\s+终子\s*\(')
    if zi is None:
        print('[RED] 找不到 终子() 函数')
        return 1
    body = '\n'.join(lines[zi:zj + 1])
    fails = []
    # ---- S2/S3/S4
    for r in rows:
        for sym in r['syms']:
            if not decl_ok(lines, sym):
                fails.append('S2 %s: 未见声明 `静 ... *%s` / `%s[...]`' % (r['name'], sym, sym))
            n = sum(1 for l in lines if sym in l)
            if n < 2:
                fails.append('S3 %s: %s 引用行数=%d (<2，空壳?)' % (r['name'], sym, n))
        if not reset_ok(body, r):
            fails.append('S4 %s: 终子() 内 未见 %s 复位 (%s)' % (r['name'], r['syms'], r['reset']))
    print('[S2-S4] 逐表 声明/引用/复位: %s' % ('PASS' if not fails else 'FAIL(%d)' % len(fails)))

    # ---- S5 反向覆盖
    R = reverse_set(body, lines)
    names = set(r['name'] for r in rows)
    miss = sorted(R - names)
    extra = sorted(names - R)
    if miss:
        fails.append('S5 终子() 复位群 有 未登记表: %s' % ','.join(miss))
    if extra:
        fails.append('S5 清单 有 不在复位群 的表: %s' % ','.join(extra))
    print('[S5] 复位群反向集(%d)=%s  == 清单(%d)  %s' % (
        len(R), ','.join(sorted(R)), len(names), 'PASS' if not miss and not extra else 'FAIL'))

    # ---- S6 变换后()
    if not re.search(r'静\s+空\s+变换后\s*\(\s*空\s*\)\s*\{\s*换代\+\+', text):
        fails.append('S6 变换后() 缺席 或 无 换代++')
    print('[S6] 变换后() 换代++: %s' % ('PASS' if re.search(r'静\s+空\s+变换后\s*\(\s*空\s*\)\s*\{\s*换代\+\+', text) else 'FAIL'))

    # ---- S7 运行时 --repeat 2
    if not a.static_only:
        cc = a.cc if os.path.isabs(a.cc) else os.path.join(REPO, a.cc)
        if not os.path.exists(cc):
            print('[环境] 编译器不存在: %s' % cc)
            return 2
        wd = tempfile.mkdtemp(prefix='_snapreg_')
        src = os.path.join(wd, 'hello.c')
        exe = os.path.join(wd, 'hello.exe')
        io.open(src, 'w', encoding='ascii', newline='\n').write(HELLO)
        env = dict(os.environ)
        for k in ('QCC_CODEGEN', 'QCC_TEST_BIN', 'QCC_DUMP', 'QCC_IR_STATS'):
            env.pop(k, None)
        rr = subprocess.run([cc, '--repeat', '2', src, '-o', exe], cwd=REPO, env=env,
                            capture_output=True, timeout=120)
        err = (rr.stderr or b'').decode('utf-8', 'replace')
        ok = (rr.returncode == 0 and os.path.exists(exe) and '[REPEAT]' in err)
        if not ok:
            fails.append('S7 --repeat 2 rc=%s repeat=%s err=%r' % (rr.returncode, '[REPEAT]' in err, err[-200:]))
        print('[S7] --repeat 2 一致性: rc=%s [REPEAT]=%s exe=%s  %s' % (
            rr.returncode, '[REPEAT]' in err, os.path.exists(exe), 'PASS' if ok else 'FAIL'))
        try:
            import shutil
            shutil.rmtree(wd, ignore_errors=True)
        except Exception:
            pass

    if fails:
        print('[FAIL] 红线 5 清单一致性 不成立:')
        for f in fails:
            print('   - ' + f)
        return 1
    print('[PASS] 红线 5 IR 一致性快照表: 清单 %d 张（终子 复位群 反向闭合）· 变换后() 换代 · --repeat 2 一致' % len(rows))
    return 0


if __name__ == '__main__':
    sys.exit(main())
