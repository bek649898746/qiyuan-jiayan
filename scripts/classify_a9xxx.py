# -*- coding: utf-8 -*-
"""classify_a9xxx.py — A9xxx 呼叫点分类台账（G2.4 / 复核裁决提前 · 2026-12-20 · 虾米）

把主源 srclib_jiayan/qcc_zh.jy 里所有 `发错误("A9xxx", ...)` 呼叫点（口径：255）逐条分类：
  - 所在函数（函数边界来自 check_partition_map.parse_functions）
  - category（语义类）
  - verdict = `该报`（用户源码非法，应拒绝）/ `候选bug`（编译器内部兜底/不变量被触发）/ `需裁定`
产物：
  manual/A9xxx分类台账.tsv   （255 行：line/code/function/category/verdict/message）
  manual/A9xxx分类报告.md    （分布 + 候选 bug 清单）
判据：扫描数 == 台账行数；全部有 category/verdict；统计自洽 → A9XXX_CLASSIFY PASS。

用法:
  python -X utf8 scripts/classify_a9xxx.py --write
  python -X utf8 scripts/classify_a9xxx.py            # 只校验（漂移/不自洽即红）
"""
import argparse
import collections
import io
import os
import re
import sys

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from check_partition_map import parse_functions  # noqa: E402

SRC_REL = 'srclib_jiayan/qcc_zh.jy'
TSV = os.path.join(ROOT, 'manual', 'A9xxx分类台账.tsv')
REPORT = os.path.join(ROOT, 'manual', 'A9xxx分类报告.md')
HIT_RE = re.compile(r'发错误\s*\(\s*"(A9\d{3})"')

CODE_CLASS = {
    'A9001': 'semantic/name-binding',
    'A9002': 'type-mismatch',
    'A9003': 'assignment/borrow-gate',
    'A9004': 'interface/contract-undeclared',
    'A9005': 'interface-not-implemented',
    'A9006': 'const-qualifier/interface',
    'A9007': 'call/named-arg',
    'A9008': 'other-internal',
    'A9009': 'preprocessor/hygiene-limit',
    'A9010': 'preprocessor/macro-limit or call-target',
    'A9011': 'dataflow-self-cycle',
    'A9101': 'other-internal',
    'A9102': 'other-internal',
    'A9103': 'macro/arity',
}

# 关键词 → (category 后缀, verdict)
KEYWORDS = [
    ('保留词', 'reserved-name', '该报'),
    ('保留类型词', 'reserved-typeword', '该报'),
    ('内建名', 'reserved-builtin', '该报'),
    ('未声明', 'undeclared', '该报'),
    ('未实现', 'not-implemented', '该报'),
    ('未支持', 'unsupported', '该报'),
    ('不支持', 'unsupported', '该报'),
    ('未定义', 'undefined', '该报'),
    ('类型错配', 'type-mismatch', '该报'),
    ('常量不可赋值', 'const-assign', '该报'),
    ('不可赋值', 'const-assign', '该报'),
    ('不可调用', 'bad-call-target', '该报'),
    ('不是 函数指针', 'bad-call-target', '该报'),
    ('超过上限', 'limit-exceeded', '该报'),
    ('超过', 'limit-exceeded', '该报'),
    ('重复', 'duplicate', '该报'),
    ('越界', 'out-of-range', '该报'),
    ('自环', 'self-cycle', '该报'),
    ('必须检查', 'error-union-check', '该报'),
    ('不变量', 'internal-invariant', '候选bug'),
    ('内部错误', 'internal-invariant', '候选bug'),
    ('不可能', 'internal-invariant', '候选bug'),
    ('不应', 'internal-invariant', '候选bug'),
    ('兜底', 'fallback', '需裁定'),
    ('未处理', 'unhandled', '需裁定'),
]

UNIT_CODE_VERDICT = {
    'A9001': '该报', 'A9002': '该报', 'A9003': '该报', 'A9004': '该报',
    'A9005': '该报', 'A9006': '该报', 'A9007': '该报', 'A9008': '需裁定',
    'A9009': '该报', 'A9010': '该报', 'A9011': '该报', 'A9101': '需裁定',
    'A9102': '需裁定', 'A9103': '该报',
}


def extract_message(lines, ln):
    """从调用行及前 3 行找最近的中文消息串。返回清洗后的片段。"""
    ctx = []
    for k in range(max(0, ln - 4), ln):
        ctx.append(lines[k])
    text = ' '.join(ctx)
    # 取最后一个 格式化到串(错缓冲, "..." 的字符串
    msgs = re.findall(r'"((?:[^"\\]|\\.)*)"', text)
    best = ''
    for m in msgs:
        if m and not re.match(r'^%[sd]', m) and m not in ('%s', '%d'):
            if any('\u4e00' <= ch <= '\u9fff' for ch in m):
                best = m
    if not best and msgs:
        best = max(msgs, key=len)
    best = best.replace('\t', ' ').replace('\n', ' ').replace('\r', ' ')
    return best[:180]


def scan():
    src = io.open(os.path.join(ROOT, SRC_REL), encoding='utf-8').read()
    lines = src.splitlines()
    funcs = parse_functions(src)
    # 函数区间索引：按行找包含该行的最小函数（排序后线性扫描）
    funcs_sorted = sorted(funcs, key=lambda f: (f['start'], -f['end']))
    rows = []
    for m in HIT_RE.finditer(src):
        code = m.group(1)
        ln = src.count('\n', 0, m.start()) + 1
        fn = '<top-level>'
        best_span = None
        for f in funcs_sorted:
            if f['start'] <= ln <= f['end']:
                span = f['end'] - f['start']
                if best_span is None or span < best_span:
                    best_span = span
                    fn = f['name']
        msg = extract_message(lines, ln)
        base = CODE_CLASS.get(code, 'other')
        cat = base
        verdict = UNIT_CODE_VERDICT.get(code, '需裁定')
        for kw, suffix, v in KEYWORDS:
            if kw in msg:
                cat = base + ':' + suffix
                if v == '候选bug':
                    verdict = '候选bug'
                elif verdict == '需裁定' and v == '该报':
                    verdict = '该报'
                break
        rows.append({
            'line': ln, 'code': code, 'function': fn, 'category': cat,
            'verdict': verdict, 'message': msg,
        })
    return rows


def render_tsv(rows):
    out = ['line\tcode\tfunction\tcategory\tverdict\tmessage']
    for r in sorted(rows, key=lambda x: x['line']):
        out.append('\t'.join(str(r[k]) for k in ('line', 'code', 'function', 'category', 'verdict', 'message')))
    return '\n'.join(out) + '\n'


def render_report(rows):
    by_code = collections.Counter(r['code'] for r in rows)
    by_verdict = collections.Counter(r['verdict'] for r in rows)
    by_fn = collections.Counter(r['function'] for r in rows)
    cand = [r for r in rows if r['verdict'] in ('候选bug', '需裁定')]
    out = []
    out.append('# A9xxx 255 呼叫点分类报告（G2.4 · 2026-12-20）')
    out.append('')
    out.append('> 口径：`发错误\\s*\\(\\s*"A9\\d{3}"` 在主源 `srclib_jiayan/qcc_zh.jy` 的命中数 = **%d**' % len(rows))
    out.append('> 台账：`manual/A9xxx分类台账.tsv`（每行一条：line / code / function / category / verdict / message）')
    out.append('> 生成器：`scripts/classify_a9xxx.py --write`（改主源后重跑；判据见同目录）')
    out.append('')
    out.append('## 一、按 verdict')
    out.append('')
    out.append('| verdict | 数 | 含义 |')
    out.append('|:--|--:|:--|')
    meanings = {
        '该报': '用户源码非法/语义不符，编译器应当拒绝（诊断码正确）',
        '候选bug': '编译器内部不变量/兜底被用户输入触发 —— 应成单排查',
        '需裁定': '语义/口径待定，需评审',
    }
    for k in ('该报', '候选bug', '需裁定'):
        out.append('| %s | %d | %s |' % (k, by_verdict.get(k, 0), meanings[k]))
    out.append('')
    out.append('## 二、按错误码')
    out.append('')
    out.append('| code | 数 | 类 |')
    out.append('|:--|--:|:--|')
    for c, n in sorted(by_code.items(), key=lambda x: (-x[1], x[0])):
        out.append('| %s | %d | %s |' % (c, n, CODE_CLASS.get(c, 'other')))
    out.append('')
    out.append('## 三、按函数（Top 15）')
    out.append('')
    out.append('| function | 数 |')
    out.append('|:--|--:|')
    for f, n in by_fn.most_common(15):
        out.append('| `%s` | %d |' % (f, n))
    out.append('')
    out.append('## 四、候选 bug / 需裁定 清单（%d 条）' % len(cand))
    out.append('')
    if cand:
        out.append('| line | code | function | verdict | message |')
        out.append('|--:|:--|:--|:--|:--|')
        for r in cand:
            out.append('| %d | %s | `%s` | %s | %s |' % (
                r['line'], r['code'], r['function'], r['verdict'],
                r['message'].replace('|', '\\|')[:140]))
    else:
        out.append('（无）')
    out.append('')
    out.append('## 五、处置口径')
    out.append('')
    out.append('- `该报`：诊断正确，保持；后续若要收敛错误码体系，按错误码家族迁移为 A1xxx/A6xxx（不在本轮改动）。')
    out.append('- `候选bug` / `需裁定`：逐条读上下文；确为内部兜底被用户输入触发者开单（台账条目），不静默。')
    out.append('')
    return '\n'.join(out)


def verify(rows):
    errs = []
    if not os.path.exists(TSV):
        return ['missing %s (run --write)' % TSV]
    lines = io.open(TSV, encoding='utf-8').read().splitlines()
    if len(lines) - 1 != len(rows):
        errs.append('TSV rows=%d != scan=%d' % (len(lines) - 1, len(rows)))
    exp_lines = render_tsv(rows).splitlines()
    if lines != exp_lines and len(lines) == len(exp_lines):
        for k, (a, b) in enumerate(zip(lines, exp_lines), 1):
            if a != b:
                errs.append('TSV drifted from current source scan at line %d (rerun --write)' % k)
                break
    for i, l in enumerate(lines[1:], 2):
        p = l.split('\t')
        if len(p) != 6:
            errs.append('TSV line %d cols=%d' % (i, len(p)))
            continue
        if p[4] not in ('该报', '候选bug', '需裁定'):
            errs.append('TSV line %d bad verdict=%s' % (i, p[4]))
        if not p[3]:
            errs.append('TSV line %d empty category' % i)
    if not os.path.exists(REPORT):
        errs.append('missing report %s' % REPORT)
    else:
        rt = io.open(REPORT, encoding='utf-8').read()
        if ('= **%d**' % len(rows)) not in rt:
            errs.append('report total mismatch')
    return errs


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--write', action='store_true')
    a = ap.parse_args(argv)
    rows = scan()
    if a.write:
        os.makedirs(os.path.dirname(TSV), exist_ok=True)
        with open(TSV, 'w', encoding='utf-8', newline='\n') as f:
            f.write(render_tsv(rows))
        with open(REPORT, 'w', encoding='utf-8', newline='\n') as f:
            f.write(render_report(rows))
        bv = collections.Counter(r['verdict'] for r in rows)
        print('A9XXX_CLASSIFY WROTE total=%d %s' % (
            len(rows), ' '.join('%s=%d' % (k, bv.get(k, 0)) for k in ('该报', '候选bug', '需裁定'))))
    errs = verify(rows)
    if errs:
        print('A9XXX_CLASSIFY FAIL: %d' % len(errs))
        for e in errs[:20]:
            print('  - ' + e)
        return 1
    print('A9XXX_CLASSIFY PASS total=%d' % len(rows))
    return 0


if __name__ == '__main__':
    sys.exit(main())
