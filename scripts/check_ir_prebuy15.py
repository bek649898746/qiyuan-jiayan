#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""check_ir_prebuy15 —— 预埋 15 组侧表 逐组对账（批次 2 · IR-2 · 2026-12-30 虾米）。

口径（总纲 §IR 结构位 · 预埋 15 组 · 12-29 实测，本脚本 现场逐组复算）：
  * 有真数据 10：实薄(暂弊) 剩系(末一二) 段双 左戊一 半退三 度散 间再(隔系一) 控式 照散(分裂) 错构(错表)
      —— 其中 照散 分裂：照散[][] 零写点，但 照散整[64] 真写（P3 刀A+ 落位）。
  * 死（零写点）5：等目/等点(EGraph) 方层(方言) 导表(语义导航) 等表(等价查询) 不变表(空；但 不变构跑() 在跑)
  * 落位判据 一句话（主源正本）：`编译结束后这份数据还有没有意义？` 有 ⟹ IR 侧表 / 无 ⟹ 前端侧表。
  * 过期注 1：`#define 尾午一 64` 注 自标「本条已过期，保留溯源」（间再/隔系一 旧「本版无源」注已过期——刀九 已真落位）。

断言：
  P1 15 组 声明 都在主源（符号存在）。
  P2 有数据 10 组：写点 >= 1（写点 = `<wsym>[...] (.<field>)? =/++ 等`，排除 ==/!=/<=/>=）。
  P3 照散 分裂：`照散[` 写点 == 0 且 `照散整[` 写点 > 0（照散整 落位 非空壳）。
  P4 死 5 组：写点 == 0（真死）；`不变构跑` 有 调用点（>1 引用 ⟹ 在跑 的 替代实现）。
  P5 落位判据 正本 字面串 在（`编译结束后这份数据还有没有意义`）。
  P6 过期注：`尾午一` 行 含 `本条已过期`。

用法: python -X utf8 scripts/check_ir_prebuy15.py
退出码: 0 = PASS / 1 = RED / 2 = 环境缺
"""
import io
import os
import re
import sys

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(REPO, 'srclib_jiayan', 'qcc_zh.jy')

# 15 组（name, 判定符号(写点用), 总纲归类, 附加, 注释/落位判据回答）
GROUPS = [
    ('实薄/暂弊', '暂弊', '有数据', '三地址码 L1 主槽（静 实薄 *暂弊）', '有 ⟹ IR 侧表'),
    ('剩系/末一二', '末一二', '有数据', 'CFG 块表（静 剩系 *末一二）', '有 ⟹ IR 侧表'),
    ('段双', '段双', '有数据', '节点级 截断标记', '有 ⟹ IR 侧表'),
    ('左戊一', '左戊一', '有数据', '类型级 范围下界', '有 ⟹ IR 侧表'),
    ('半退三', '半退三', '有数据', '类型级 范围上界', '有 ⟹ IR 侧表'),
    ('度散', '度散', '有数据', '类型级 父类型序', '有 ⟹ IR 侧表'),
    ('间再/隔系一', '隔系一', '有数据', 'pass 分析缓存 + 换代失效', '有 ⟹ IR 侧表'),
    ('控式', '控式', '有数据', '结构化控制流 节点标记', '有 ⟹ IR 侧表'),
    ('照散', '照散', '有数据', '分裂：照散[][] 零写点 / 照散整[64] 真写', '有 ⟹ IR 侧表'),
    ('错构/错表', '错表', '有数据', '错误 → IR 坐标（诊断期）', '无 ⟹ 诊断侧（成功编译后无意义）'),
    ('等目/等点', '等目', '死', 'EGraph 等价类（零写点）', '无源 ⟹ 不做'),
    ('方层', '方层', '死', '方言分层（零写点）', '无源 ⟹ 不做'),
    ('导表', '导表', '死', '语义导航（零写点）', '无源 ⟹ 不做'),
    ('等表', '等表', '死', '等价查询（零写点）', '无源 ⟹ 不做'),
    ('不变表/不变构', '不变表', '死', '空壳；替代 不变构跑() 在跑（直接检查 4 条）', '直接检查 ⟹ 不进 表'),
]


def scan_writes(lines, sym):
    """返回 (行数, 行号表)：<sym>[...] (.<field>)? =/++ 等 写点（排除 比较符 / 注释行）。"""
    pat = re.compile(re.escape(sym) + r'\s*\[[^\]]*\](\s*\.[\u4e00-\u9fffA-Za-z0-9_]+)?(\s*\[[^\]]*\])?\s*(\+\+|--|\+=|-=|\|=|&=|\^=|=)(?!=)')
    hits = []
    for i, l in enumerate(lines):
        s = l.strip()
        if s.startswith('/*') or s.startswith('*'):
            continue
        for m in pat.finditer(l):
            st = m.start()
            prev = l[:st].rstrip()
            if prev.endswith(('=', '!', '<', '>')):
                continue
            hits.append(i + 1)
            break
    return len(hits), hits


def main():
    if not os.path.exists(SRC):
        print('[环境] 主源缺: %s' % SRC)
        return 2
    text = io.open(SRC, encoding='utf-8').read()
    lines = text.splitlines()
    fails = []
    print('%-14s %-6s %-6s %-6s %s' % ('组', '归类', '写点', '期望', '落位判据 / 注'))
    n_live = n_dead = 0
    for name, sym, cls, extra, dec in GROUPS:
        if sym not in text:
            fails.append('P1 %s: 符号 %s 不存在' % (name, sym))
            continue
        w, wl = scan_writes(lines, sym)
        if name == '照散':
            w2, wl2 = scan_writes(lines, '照散整')
            ok = (w == 0 and w2 > 0)
            print('%-14s %-6s %-6s %-6s %s  [照散=[][]=%d, 照散整[]=%d]' % (name, cls, w, '0&>0', dec, w, w2))
            if not ok:
                fails.append('P3 照散 分裂 不成立: 照散[][]=%d (期望0), 照散整[]=%d (期望>0)' % (w, w2))
            n_live += 1
            continue
        if cls == '死':
            ok = (w == 0)
            print('%-14s %-6s %-6s %-6s %s' % (name, cls, w, '0', dec))
            if not ok:
                fails.append('P4 %s 期望零写点, 实测 %d 行 %s' % (name, w, wl[:3]))
            n_dead += 1
        else:
            ok = (w >= 1)
            print('%-14s %-6s %-6s %-6s %s' % (name, cls, w, '>=1', dec))
            if not ok:
                fails.append('P2 %s 期望写点>=1, 实测 0' % name)
            n_live += 1
    # ---------- 附加断言
    # P4b 不变构跑 在跑（替换 不变表 空壳）
    calls = [i + 1 for i, l in enumerate(lines) if '不变构跑(' in l]
    if len(calls) < 2:
        fails.append('P4b 不变构跑 只有 %d 处引用（<2 ⟹ 未在跑）' % len(calls))
    # P5 落位判据 正本
    if '编译结束后这份数据还有没有意义' not in text:
        fails.append('P5 落位判据 正本 字面串 不在主源')
    # P6 过期注
    exp = [i + 1 for i, l in enumerate(lines) if ('#define 尾午一' in l and '本条已过期' in l)]
    if not exp:
        fails.append('P6 `尾午一` 过期注（本条已过期）不在')
    # 统计口径打印
    print('---')
    print('总纲口径: 有数据=%d (其中 照散 分裂=1) · 死=%d (其中 不变表 空+替代 不变构跑 在跑, 引用=%d)' % (
        n_live, n_dead, len(calls)))
    print('过期注: #define 尾午一 处 自标 本条已过期 (行 %s) —— 间再/隔系一 旧「本版无源」注已过期（刀九已真落位）' % (exp[:1] or '-'))
    if fails:
        print('[FAIL] 预埋 15 组 对账 不成立:')
        for f in fails:
            print('   - ' + f)
        return 1
    print('[PASS] 预埋 15 组: 有数据 %d (照散 分裂) · 死 %d (不变构跑 在跑) · 落位判据 正本 在 · 过期注 在' % (n_live, n_dead))
    return 0


if __name__ == '__main__':
    sys.exit(main())
