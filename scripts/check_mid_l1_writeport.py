#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""check_mid_l1_writeport —— 红线 6 · L1 唯一写口 & `暂弊` 直写 18 处 口径复核（批次 2 · IR-3 · 2026-12-30 虾米）。

口径（总纲 红线 6：L1 只走 发抽象/发子抽象 唯一写口；例外 2 处不得新增 —— 例外计数待复核）：
  主源 现场扫描 `暂弊[...]` 写点（按**行**计；排除 ==/!=/<=/>= 与注释行）：
    - 写口内：`发抽象` 体内 4 行 · `发子抽象` 体内 1 行
    - 值属性 单写口：`值属标` 体内 1 行
    - 写口外：12 行（= 装比较属性 1 + 码生成浮 2 + 码生成核 9）
    ⟹ 合计 18 行（= 总纲「直写 18 处 / 写口外 12」）。
  复核（是否 绕过写口 新建指令 / 是否 已补偿）：
    * 写口外 12 行 只写 3 个字段：`.现高` 9（类型码/属性位 后置校正）· `.算子` 2（右移 符号校正，前置 `暂弊[数].算子 == 抽逻/抽算右移`）· `.首利一` 1（`抽存` 值槽 回填，前置 `暂弊[数].算子 == 抽存`）
    * 写口外 0 行 写 `.元` / `.串值二` / `.剩十` ⟹ 无 绕过写口 新建/改指令操作数（def-use 边 仍由 写口内 `记用途(源一/源二)` 唯一产生）
    * 写口内 `发抽象` 含 `记用途(源一, 节号)` + `记用途(源二, 节号)` ⟹ def-use 补偿 在写口内 一次落齐

断言：
  W1 写点 总行数 == 18
  W2 发抽象 4 · 发子抽象 1 · 值属标 1 · 写口外 12
  W3 写口外 字段分布: 现高=9 算子=2 首利一=1 其它=0
  W4 写口外 `.算子` 2 行 均带 前置 `暂弊[...].算子 == 抽..右移` 判据
  W5 写口外 `.首利一` 1 行 带 前置 `暂弊[...].算子 == 抽存`
  W6 写口内 发抽象 有 `记用途(源一, 节号)` 与 `记用途(源二, 节号)`

用法: python -X utf8 scripts/check_mid_l1_writeport.py
退出码: 0 = PASS / 1 = RED / 2 = 环境缺
"""
import io
import os
import re
import sys

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(REPO, 'srclib_jiayan', 'qcc_zh.jy')
WRITE_RE = re.compile(r'暂弊\s*\[[^\]]*\]\s*(\.[\u4e00-\u9fffA-Za-z0-9_]+)?\s*(\+\+|--|\+=|-=|\|=|&=|\^=|=)(?!=)')
FUNC_RE = re.compile(r'^静\s+\S+\s+([\u4e00-\u9fffA-Za-z0-9_]+)\s*\(')


def owner(lines, idx):
    for j in range(idx, -1, -1):
        if lines[j][:1] not in (' ', '\t'):
            m = FUNC_RE.match(lines[j])
            if m:
                return m.group(1), j + 1
    return '?', 0


def main():
    if not os.path.exists(SRC):
        print('[环境] 主源缺: %s' % SRC)
        return 2
    text = io.open(SRC, encoding='utf-8').read()
    lines = text.splitlines()
    writes = []
    for i, l in enumerate(lines):
        s = l.strip()
        if not s or s.startswith('/*') or s.startswith('*') or s.startswith('//'):
            continue
        m = WRITE_RE.search(l)
        if not m:
            continue
        st = l[:m.start()].rstrip()
        if st.endswith(('=', '!', '<', '>')):
            continue
        fn, fl = owner(lines, i)
        field = (m.group(1) or '').lstrip('.') or '(整槽)'
        writes.append({'line': i + 1, 'fn': fn, 'fnline': fl, 'field': field, 'text': l})

    in_abs = [w for w in writes if w['fn'] == '发抽象']
    in_sub = [w for w in writes if w['fn'] == '发子抽象']
    attr = [w for w in writes if w['fn'] == '值属标']
    out = [w for w in writes if w['fn'] not in ('发抽象', '发子抽象', '值属标')]

    fails = []
    # W1
    if len(writes) != 18:
        fails.append('W1 写点总行数=%d (期望 18)' % len(writes))
    # W2
    if not (len(in_abs) == 4 and len(in_sub) == 1 and len(attr) == 1 and len(out) == 12):
        fails.append('W2 分类 发抽象=%d(期望4) 发子抽象=%d(期望1) 值属标=%d(期望1) 写口外=%d(期望12)' % (
            len(in_abs), len(in_sub), len(attr), len(out)))
    # W3
    fc = {}
    for w in out:
        fc[w['field']] = fc.get(w['field'], 0) + 1
    exp_fc = {'现高': 9, '算子': 2, '首利一': 1}
    if fc != exp_fc:
        fails.append('W3 写口外 字段分布=%r (期望 %r)' % (fc, exp_fc))
    # W4
    for w in out:
        if w['field'] == '算子':
            if not re.search(r'暂弊\[[^\]]*\]\.算子\s*==\s*(抽逻右移|抽算右移)', w['text']):
                fails.append('W4 写口外 .算子 行 L%d 无 前置 右移判据' % w['line'])
        elif w['field'] == '首利一':
            if not re.search(r'暂弊\[[^\]]*\]\.算子\s*==\s*抽存', w['text']):
                fails.append('W5 写口外 .首利一 行 L%d 无 前置 `== 抽存` 判据' % w['line'])
    # W6
    abs_body = '\n'.join(lines[in_abs[0]['fnline'] - 1: (in_abs[0]['fnline'] - 1 + 40)]) if in_abs else ''
    if '记用途(源一, 节号)' not in abs_body or '记用途(源二, 节号)' not in abs_body:
        fails.append('W6 发抽象 体内 未见 记用途(源一/源二, 节号) 补偿')

    print('暂弊 直写 按行 扫描: total=%d  (发抽象=%d 发子抽象=%d 值属标=%d 写口外=%d)' % (
        len(writes), len(in_abs), len(in_sub), len(attr), len(out)))
    for w in writes:
        tag = w['fn'] if w['fn'] in ('发抽象', '发子抽象', '值属标') else 'OUT:' + w['fn']
        print('  L%-5d %-16s .%-4s %s' % (w['line'], tag, w['field'], w['text'].strip()[:110]))
    print('写口外 字段分布: %r' % fc)
    print('写口内 发抽象 记用途 补偿: %s' % ('有' if '记用途(源一, 节号)' in abs_body and '记用途(源二, 节号)' in abs_body else '无'))
    if fails:
        print('[FAIL] 红线 6 口径复核 不成立:')
        for f in fails:
            print('   - ' + f)
        return 1
    print('[PASS] 红线 6 口径复核: 18 处 直写 = 写口内 5 + 值属性写口 1 + 写口外 12（仅 属性位/符号/值槽 后置校正，0 新建指令）· def-use 补偿 在写口内')
    return 0


if __name__ == '__main__':
    sys.exit(main())
