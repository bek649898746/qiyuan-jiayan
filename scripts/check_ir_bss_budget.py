#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""check_ir_bss_budget —— `前亥一/前亥二` 宏门 + BSS 实占清单 进 peak 账（批次 2 · IR-4 · 2026-12-30 虾米）。

背景（总纲 红线 4 补项）：peak hello<=64 / self<=512 的 账 里 缺「结构位 BSS 实占」一块；
  预埋区 `前亥一` 已开（2026-09-01 起 脱宏门 前移 的 表 实占 BSS）· `前亥二`（SSA φ + 支配树）仍未启用。

断言：
  B1 宏门：`#define 前亥一 1` 在；`#define 前亥二` 只在 `#ifdef 前亥二` 块内（未启用 ⟹ 零占用）。
  B2 前移表 已出宏门（真占 BSS）：`静 实薄 *暂弊` / `静 剩系 *末一二` 的 行 都在 `#ifdef 前亥一` 之前。
  B3 前亥二 块内 声明 `支父`/`支深`/`前表`（未启用 ⟹ 不参与编译）。
  B4 编译器 exe PE `.bss` 实占 可读（默认 qcc_zh_seed.exe）：> 0；作为「结构位 BSS 实占」权威口径 打印。
  B5 主源 静态数组 清单（可数 基类型/指针 数组：>=4KB 的 大表 全列 + 合计）；合计 <= PE .bss（口径自洽）。
  B6 进 peak 账：check_peak_commit.py 含 `pe_bss_mb` 且结果写 `res['bss']`（peak 报告 已 含 BSS 实占）。

用法: python -X utf8 scripts/check_ir_bss_budget.py [--cc qcc_zh_seed.exe]
退出码: 0 = PASS / 1 = RED / 2 = 环境缺
"""
import argparse
import io
import os
import re
import struct
import sys

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(REPO, 'srclib_jiayan', 'qcc_zh.jy')
PEAK = os.path.join(REPO, 'scripts', 'check_peak_commit.py')
SIZES = {'整': 4, '短': 2, '字': 1, '长': 8, '无': 1, '空': 8, '长 长': 8}


def pe_bss(path):
    d = open(path, 'rb').read(65536)
    if d[:2] != b'MZ':
        return None
    e = struct.unpack_from('<I', d, 0x3c)[0]
    if d[e:e + 4] != b'PE\0\0':
        return None
    nsec = struct.unpack_from('<H', d, e + 6)[0]
    optsz = struct.unpack_from('<H', d, e + 20)[0]
    secoff = e + 24 + optsz
    tot = 0
    for i in range(nsec):
        p = secoff + i * 40
        nm = d[p:p + 8].rstrip(b'\0').decode('ascii', 'replace')
        vsz = struct.unpack_from('<I', d, p + 8)[0]
        if nm == '.bss':
            tot += vsz
    return tot


def scan_static_arrays(lines):
    rows = []
    for i, l in enumerate(lines):
        s = l.strip()
        if not s.startswith('静'):
            continue
        body = s[1:].strip()
        code = re.split(r'/\*', body)[0].strip()
        for decl in code.split(';'):
            d = decl.strip()
            if not d or '(' in d:
                continue
            m = re.match(r'^([\u4e00-\u9fffA-Za-z_][\u4e00-\u9fffA-Za-z0-9_\s]*?)\s+(\*?\s*[\u4e00-\u9fffA-Za-z_][\u4e00-\u9fffA-Za-z0-9_]*)\s*((\[[^\]]*\])+)\s*(=.*)?$', d)
            if not m:
                continue
            typ, name, dims = m.group(1).strip(), m.group(2).replace(' ', ''), m.group(3)
            base = typ.replace(' ', '')
            w = 8 if ('*' in base) else SIZES.get(base)
            if w is None:
                continue
            n, ok = 1, True
            for dm in re.findall(r'\[([^\]]*)\]', dims):
                dm = dm.strip()
                if dm.isdigit():
                    n *= int(dm)
                else:
                    ok = False
            if not ok:
                continue
            rows.append((n * w, i + 1, name, typ, dims))
    rows.sort(reverse=True)
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(REPO, 'qcc_zh_seed.exe'))
    a = ap.parse_args()
    if not os.path.exists(SRC):
        print('[环境] 主源缺: %s' % SRC)
        return 2
    lines = io.open(SRC, encoding='utf-8').read().splitlines()
    text = '\n'.join(lines)
    fails = []

    # ---- B1 宏门
    i_qh1def = [i + 1 for i, l in enumerate(lines) if re.match(r'\s*#define\s+前亥一\s+1\b', l)]
    i_ifdef2 = [i + 1 for i, l in enumerate(lines) if re.match(r'\s*#ifdef\s+前亥二\b', l)]
    i_endif2 = [i + 1 for i, l in enumerate(lines) if re.match(r'\s*#endif\s*/\*\s*前亥二\s*\*/', l)]
    i_qh2def = [i + 1 for i, l in enumerate(lines) if re.match(r'\s*#define\s+前亥二\b', l)]
    ok1 = bool(i_qh1def)
    if not ok1:
        fails.append('B1 `#define 前亥一 1` 不在')
    ok2 = False
    if i_ifdef2 and i_endif2 and i_qh2def:
        ok2 = all(i_ifdef2[0] < x < i_endif2[0] for x in i_qh2def) and i_ifdef2[0] > i_qh1def[0] if i_qh1def else False
    if not (len(i_ifdef2) >= 1 and len(i_qh2def) >= 1 and ok2):
        fails.append('B1 前亥二 宏门 形态异常: #ifdef=%s #define=%s endif=%s' % (i_ifdef2[:2], i_qh2def[:2], i_endif2[:2]))
    print('[B1] 前亥一 开 (L%s) · 前亥二 未启用 (#ifdef L%s / #define L%s / #endif L%s)' % (
        i_qh1def[:1], i_ifdef2[:1], i_qh2def[:1], i_endif2[:1]))

    # ---- B2 前移表 出宏门
    i_qh1 = 0
    for i, l in enumerate(lines):
        if re.match(r'\s*#ifdef\s+前亥一\b', l):
            i_qh1 = i + 1
            break
    for decl, nm in [('静 实薄 *暂弊', '暂弊'), ('静 剩系 *末一二', '末一二')]:
        hit = [i + 1 for i, l in enumerate(lines) if decl in l]
        if not hit or (i_qh1 and not (hit[0] < i_qh1)):
            fails.append('B2 %s 声明 不在 `#ifdef 前亥一` 之前 (hit=%s, ifdef=%d) ⟹ 未脱宏门/未落位?' % (nm, hit[:2], i_qh1))
    print('[B2] 前移表 脱宏门（#ifdef 前亥一 在 L%d）: %s' % (i_qh1, 'PASS' if not fails else '见 fail'))

    # ---- B3 前亥二 块内 声明
    blk = '\n'.join(lines[i_ifdef2[0] - 1:i_endif2[0]]) if i_ifdef2 and i_endif2 else ''
    for nm in ['支父', '支深', '前表']:
        if nm not in blk:
            fails.append('B3 前亥二 块内 未见 %s 声明' % nm)
    print('[B3] 前亥二 块内 支父/支深/前表 声明: %s' % ('PASS' if all(n in blk for n in ['支父', '支深', '前表']) else 'FAIL'))

    # ---- B4 PE .bss
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(REPO, a.cc)
    bss = None
    if os.path.exists(cc):
        try:
            bss = pe_bss(cc)
        except Exception:
            bss = None
    if not bss:
        print('[环境] 编译器缺或非 PE: %s' % cc)
        return 2
    print('[B4] 编译器 %s PE .bss 实占 = %d B (%.2f MB) —— 结构位 BSS 实占 权威口径' % (
        os.path.basename(cc), bss, bss / 1048576.0))

    # ---- B5 静态数组 清单
    rows = scan_static_arrays(lines)
    tot = sum(r[0] for r in rows)
    big = [r for r in rows if r[0] >= 4096]
    print('[B5] 主源 可数 静态数组 %d 张 合计 %.2f MB；>=4KB 大表 %d 张:' % (len(rows), tot / 1048576.0, len(big)))
    for b, ln, name, typ, dims in big[:20]:
        print('       %8.1f KB  L%-6d %s %s%s' % (b / 1024.0, ln, typ, name, dims))
    if tot > bss:
        fails.append('B5 可数 静态数组 合计 %d B > PE .bss %d B（口径不自洽）' % (tot, bss))
    print('       —— 合计 %.2f MB ≤ PE .bss %.2f MB（余 %.2f MB = 结构体数组/构 表 等 未可数类）' % (
        tot / 1048576.0, bss / 1048576.0, (bss - tot) / 1048576.0))

    # ---- B6 进 peak 账
    ptxt = io.open(PEAK, encoding='utf-8').read() if os.path.exists(PEAK) else ''
    ok6 = ('pe_bss_mb' in ptxt) and ("res['bss']" in ptxt)
    if not ok6:
        fails.append('B6 check_peak_commit.py 未 接 BSS 实占（缺 pe_bss_mb / res[bss]）')
    print('[B6] peak 账 含 BSS 实占: %s' % ('PASS' if ok6 else 'FAIL'))

    if fails:
        print('[FAIL] BSS 宏门/BSS 实占 账 不成立:')
        for f in fails:
            print('   - ' + f)
        return 1
    print('[PASS] 前亥一 开/前亥二 关 · BSS 实占 %.2f MB (PE .bss) · 可数 清单 %.2f MB · peak 账 已含 BSS' % (
        bss / 1048576.0, tot / 1048576.0))
    return 0


if __name__ == '__main__':
    sys.exit(main())
