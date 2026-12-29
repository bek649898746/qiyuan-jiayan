#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""_check_mid_bit_registry.py —— 中端位号登记判据（第二版 · 启元 · 2026-12-29 17:5x 实测）

来历（审计岗递刀，蓝图 §4「落地判据」的落地）：
  位号 = 中端 15 个 bit（`中端禁表 = 32767` = 位 0..14）。**只剩 8192 / 16384 两个空位**。
  靠记性记位号 ⟹ 撞位 / 漏登记 / 注释过期（本轮就抓到「全 9 位 OR」过期，实际 13 位）。
  本脚本把位号变成**可机判**：五条断言，全过才 PASS。

断言：
  (a) 源码里每个 `中端允(N)` 的 N **必须是 2 的幂**且 `N <= 16384`
  (b) `中端有开()` 位集 ⊖ `中端pass调度()` 位集 == 本文件 REGISTRY 里标 `hollow` 的位集
      （今天 = 空集 ⟹ 已修好；蓝图写的「今天差集 {2}」已过期）
  (c) 每个 N 满足 `32767 & N != 0`（红线 3：不许碰 32767 掩码之外的位）
  (d) **注释一致性**：`中端有开()` 注释里若写「全 N 位 OR」，N 必须等于实到位数
      —— 这条是**今天真红**的那条（注释写 9，实际 13）
  (e) **登记覆盖**：源码里出现过的位号必须在 REGISTRY 里（新增位不登记 ⟹ FAIL）

用法（在甲言仓库根）：
  python scripts/_check_mid_bit_registry.py            # 默认读 srclib_jiayan/qcc_zh.jy
  python scripts/_check_mid_bit_registry.py --src <主源>
退出码：0 = PASS / 1 = RED
"""
import argparse
import io
import os
import re
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# ── 位号登记表 · 第二版（2026-12-29 17:4x 实测 · 工作区 qcc_zh.jy 62,543 行）──────────
#  位 : (代号, 归属/一句话, 状态)    状态 ∈ implemented | hollow（有开关但空壳）
REGISTRY = {
    1: ('dce', 'K3 SSA 死赋值 / DCE', 'implemented'),
    2: ('cse', 'M4d 块内冗余成员 load CSE（12-29 起真实现；此前为空壳）', 'implemented'),
    4: ('gvn', 'K5 GVN（语句内 CSE）+ M4e 白名单外可证切片', 'implemented'),
    8: ('licm', 'K6 LICM 循环不变纯计算 hoist + M4f 成员 load hoist', 'implemented'),
    16: ('rot', 'K4a 位旋转识别（不是循环旋转）', 'implemented'),
    32: ('promo', 'K4v 循环标量寄存提升', 'implemented'),
    64: ('magic', 'M4c 32 位常量除/余 magic', 'implemented'),
    128: ('unroll', 'M4b 已提升白名单循环 ×2 展开（12-29）', 'implemented'),
    256: ('inline', 'M5a 无循环 static leaf 内联（解析期 · 12-29）', 'implemented'),
    512: ('cmov', 'M4g if-conversion / cmov 试点（12-29）', 'implemented'),
    1024: ('argpass', 'M5b 多参 Win64 ABI 直传（12-29）', 'implemented'),
    2048: ('devirt', 'M5c 静态函数指针表 devirtualization（12-29）', 'implemented'),
    4096: ('aa', 'M7 AA / 逃逸对象精化（12-29 16:54 工作区 · 未提交）', 'implemented'),
    8192: ('loop', '1d-1a 环侧表只读（per-loop 结构：循环头/回边源/嵌套深度/出口集；只读旁写）', 'implemented'),
    16384: ('ra', '1c-3a RA 只读接线（快照/租借表/中目；放行集 r8/r9；3b 才改号）', 'implemented'),
}
# 空闲位（15 个 bit 里最后两个）
FREE = []
MASK = 32767          # 中端禁表 = 位 0..14
MAX_BIT = 16384       # 最后一位


def find_body(lines, head_re, max_scan=40):
    """定位函数体（从含 head_re 的行起，到首个行首 `}` 止）。返回 (行区间下标列表, 起始行号 1-based)。"""
    for i, L in enumerate(lines):
        if re.search(head_re, L):
            body = []
            for j in range(i, min(i + max_scan, len(lines))):
                body.append((j + 1, lines[j]))
                if j > i and lines[j].strip() == '}':
                    break
            return body, i + 1
    return None, None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--src', default=os.path.join(REPO, 'srclib_jiayan', 'qcc_zh.jy'))
    args = ap.parse_args()

    with io.open(args.src, 'r', encoding='utf-8-sig', errors='replace') as f:
        lines = f.read().splitlines()

    bad = []
    info = []

    # ── 全局 中端允(N) 位号集 ─────────────────────────────────────────────
    allow = {}
    for n, L in enumerate(lines, 1):
        for m in re.finditer(r'中端允\((\d+)\)', L):
            b = int(m.group(1))
            allow.setdefault(b, []).append(n)
    if not allow:
        bad.append('(a) 源码里找不到 中端允(N) —— 主源结构变了，判据失明')
    bits = sorted(allow)
    info.append('源码出现位号 %d 个: %s' % (len(bits), ','.join(str(x) for x in bits)))
    info.append('主源: %s (%d 行)' % (args.src, len(lines)))

    # ── (a) 2 的幂 + <= 16384 ────────────────────────────────────────────
    for b in bits:
        if b <= 0 or (b & (b - 1)) != 0:
            bad.append('(a) 位 %d 不是 2 的幂' % b)
        if b > MAX_BIT:
            bad.append('(a) 位 %d > %d（超出 15 位掩码）' % (b, MAX_BIT))

    # ── (b) 中端有开 位集 ⊖ 中端pass调度 位集 == 空壳集 ────────────────────
    def bits_in(body):
        s = set()
        for _, L in body:
            for m in re.finditer(r'中端允\((\d+)\)', L):
                s.add(int(m.group(1)))
        return s

    def table_bits(lines):
        # P0-BUD-3 (2026-12-29): 中端有开 改 位循环(中端位表) 后, 位集 从 位表 取
        for L in lines:
            if '中端位表[' in L and '=' in L and '{' in L:
                mm = re.search(r'\{([^}]*)\}', L)
                if mm:
                    return set(int(x.strip()) for x in mm.group(1).split(',') if x.strip().isdigit())
        return None

    b_youkai, ln_youkai = find_body(lines, r'中端有开\s*\(\s*空\s*\)')
    b_diaodu, ln_diaodu = find_body(lines, r'中端pass调度\s*\(\s*空\s*\)')
    if not b_youkai or not b_diaodu:
        bad.append('(b) 找不到 中端有开() 或 中端pass调度() 函数体')
    else:
        sy, sd = bits_in(b_youkai), bits_in(b_diaodu)
        _tb = table_bits(lines)
        if _tb is not None:
            sy = _tb
        hollow = set(k for k, v in REGISTRY.items() if v[2] == 'hollow')
        diff = sy - sd
        info.append('中端有开(L%d) %d 位 / 中端pass调度(L%d) %d 位 / 差集 %s'
                    % (ln_youkai, len(sy), ln_diaodu, len(sd), sorted(diff) or '空'))
        if diff != hollow:
            bad.append('(b) 差集 %s != 登记空壳集 %s' % (sorted(diff), sorted(hollow)))
        for b in sorted(sy - set(REGISTRY)):
            bad.append('(b) 中端有开 里有未登位号 %d' % b)

        # ── (d) 注释「全 N 位 OR」与实到位数一致 ──────────────────────────
        head_line = b_youkai[0][1]
        m = re.search(r'全\s*(\d+)\s*位', head_line)
        if m:
            claimed = int(m.group(1))
            if claimed != len(sy):
                bad.append('(d) 中端有开 注释写「全 %d 位 OR」，实际 %d 位（L%d 注释过期）'
                           % (claimed, len(sy), ln_youkai))

    # ── (c) 32767 & N != 0 ───────────────────────────────────────────────
    for b in bits:
        if (MASK & b) == 0:
            bad.append('(c) 位 %d 在掩码 32767 之外（红线 3）' % b)

    # ── (e) 登记覆盖 ─────────────────────────────────────────────────────
    for b in bits:
        if b not in REGISTRY and b not in FREE:
            bad.append('(e) 位 %d 源码里用了但没登记' % b)
    for b in FREE:
        if b in bits:
            bad.append('(e) 位 %d 已登记为「空闲」但源码里出现了' % b)

    # ── 汇总 ─────────────────────────────────────────────────────────────
    for x in info:
        print('[info] ' + x)
    used = [b for b in bits if b in REGISTRY]
    print('[info] 已登记占用 %d 位: %s' % (len(used), ','.join('%d=%s' % (b, REGISTRY[b][0]) for b in used)))
    print('[info] 空闲位: %s（★16384 是最后一位）' % (','.join(str(x) for x in FREE) if FREE else '无'))
    if bad:
        print('== 中端位号登记判据: FAIL ==')
        for x in bad:
            print('  - ' + x)
        return 1
    print('== 中端位号登记判据: PASS ==')
    return 0


if __name__ == '__main__':
    sys.exit(main())
