# -*- coding: utf-8 -*-
"""check_partition_map.py — WP7 分区表（分区 → 行区间）漂移闸（G2.4 · 2026-12-20 · 虾米）

scripts/partition_map.tsv 记录：9 个巨型函数（Top9 by lines）+ 其余 gap 区间，
按行排序、无重叠、完整覆盖主源 1..source_lines。

判据（漂移即红）：
  1. 从主源重新解析函数边界（去注释/字符串 + 括号匹配）→ 取 Top9 巨型函数；
  2. TSV 的 giant_function 分区与 Top9 逐项一致（name/start_line/end_line/lines）；
  3. 所有分区按行连续覆盖 1..source_lines、无重叠、lines/share_pct 可复算；
  4. TSV 头部 source_lines 与主源实际一致。

用法:
  python -X utf8 scripts/check_partition_map.py            # 校验（只读）
  python -X utf8 scripts/check_partition_map.py --write    # 重生成 TSV（主源改动后）
"""
import argparse
import io
import os
import re
import sys

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SRC_REL = 'srclib_jiayan/qcc_zh.jy'
TSV = os.path.join(HERE, 'partition_map.tsv')
TOP_N = 9


def strip_comments_strings(text):
    out = list(text)
    i = 0
    n = len(text)
    state = 'code'
    while i < n:
        c = text[i]
        if state == 'code':
            if c == '/' and i + 1 < n and text[i + 1] == '/':
                state = 'line'; out[i] = out[i + 1] = ' '; i += 2; continue
            if c == '/' and i + 1 < n and text[i + 1] == '*':
                state = 'block'; out[i] = out[i + 1] = ' '; i += 2; continue
            if c == '"':
                state = 'str'; out[i] = ' '; i += 1; continue
            if c == "'":
                state = 'chr'; out[i] = ' '; i += 1; continue
            i += 1
        elif state == 'line':
            if c == '\n':
                state = 'code'
            else:
                out[i] = ' '
            i += 1
        elif state == 'block':
            if c == '*' and i + 1 < n and text[i + 1] == '/':
                out[i] = out[i + 1] = ' '; state = 'code'; i += 2; continue
            if c != '\n':
                out[i] = ' '
            i += 1
        else:
            q = '"' if state == 'str' else "'"
            if c == '\\':
                out[i] = ' '
                if i + 1 < n:
                    out[i + 1] = ' '
                i += 2; continue
            if c == q:
                state = 'code'
            if c != '\n':
                out[i] = ' '
            i += 1
    return ''.join(out)


def _line_of(clean, pos):
    return clean.count('\n', 0, pos) + 1


def parse_functions(src):
    """返回 [{name,start,end,lines}]（1-based 行号，含函数签名首行到闭合 } 行）。"""
    clean = strip_comments_strings(src)
    n = len(clean)
    funcs = []
    for m in re.finditer(r'(?m)^[ \t]*(?:静|整|空|字|双|常|长|短|无符号|无)[ \t]+', clean):
        start = m.start()
        lp = clean.find('(', start)
        semi = clean.find(';', start)
        brace0 = clean.find('{', start)
        if lp < 0:
            continue
        if semi >= 0 and semi < lp:
            continue
        if brace0 >= 0 and brace0 < lp:
            continue
        head = clean[start:lp]
        if '=' in head or '[' in head:
            continue
        ids = re.findall(r'[\u4e00-\u9fffA-Za-z_][\w\u4e00-\u9fff]*', head)
        if len(ids) < 2:
            continue
        name = ids[-1]
        depth = 0
        i = lp
        while i < n:
            if clean[i] == '(':
                depth += 1
            elif clean[i] == ')':
                depth -= 1
                if depth == 0:
                    break
            i += 1
        if depth != 0:
            continue
        j = i + 1
        while j < n and clean[j] in ' \t\r\n':
            j += 1
        if j >= n or clean[j] != '{':
            continue
        d = 0
        k = j
        while k < n:
            if clean[k] == '{':
                d += 1
            elif clean[k] == '}':
                d -= 1
                if d == 0:
                    break
            k += 1
        if d != 0:
            continue
        s = _line_of(clean, start)
        e = _line_of(clean, k)
        funcs.append({'name': name, 'start': s, 'end': e, 'lines': e - s + 1})
    return funcs


def build_rows(src):
    lines = src.splitlines()
    nlines = len(lines)
    funcs = parse_functions(src)
    # Top9：按行数降序，并列按 start 升序
    top = sorted(funcs, key=lambda f: (-f['lines'], f['start']))[:TOP_N]
    giant = []
    for rank, f in enumerate(top, 1):
        share = round(f['lines'] * 100.0 / nlines, 2)
        giant.append({
            'partition': 'G%d' % rank,
            'kind': 'giant_function',
            'name': f['name'],
            'start_line': f['start'],
            'end_line': f['end'],
            'lines': f['lines'],
            'share_pct': '%.2f' % share,
            'note': 'top9 #%d (largest by lines)' % rank,
        })
    ordered = sorted(giant, key=lambda r: r['start_line'])
    rows = []
    cur = 1
    gap_i = 0
    for g in ordered:
        if g['start_line'] > cur:
            gap_i += 1
            gl = g['start_line'] - cur
            rows.append({
                'partition': 'GAP%02d' % gap_i,
                'kind': 'gap',
                'name': 'rest-%02d' % gap_i,
                'start_line': cur,
                'end_line': g['start_line'] - 1,
                'lines': gl,
                'share_pct': '%.2f' % (gl * 100.0 / nlines),
                'note': 'remainder before next giant function',
            })
        rows.append(g)
        cur = g['end_line'] + 1
    if cur <= nlines:
        gap_i += 1
        gl = nlines - cur + 1
        rows.append({
            'partition': 'GAP%02d' % gap_i,
            'kind': 'gap',
            'name': 'rest-%02d' % gap_i,
            'start_line': cur,
            'end_line': nlines,
            'lines': gl,
            'share_pct': '%.2f' % (gl * 100.0 / nlines),
            'note': 'tail remainder',
        })
    return nlines, rows, top


def render_tsv(nlines, rows):
    out = [
        '# schema: jiayan-partition-map/1',
        '# source: %s' % SRC_REL,
        '# source_lines: %d' % nlines,
        '# note: 9 giant functions (Top9 by lines) + gap ranges, sorted by line, cover 1..source_lines without overlap',
        'partition\tkind\tname\tstart_line\tend_line\tlines\tshare_pct\tnote',
    ]
    for r in rows:
        out.append('\t'.join(str(r[k]) for k in (
            'partition', 'kind', 'name', 'start_line', 'end_line', 'lines', 'share_pct', 'note')))
    return '\n'.join(out) + '\n'


def parse_tsv(text):
    meta = {}
    rows = []
    header = None
    for line in text.splitlines():
        if line.startswith('#'):
            m = re.match(r'#\s*([A-Za-z_]+):\s*(.*)$', line)
            if m:
                meta[m.group(1)] = m.group(2).strip()
            continue
        if not line.strip():
            continue
        parts = line.split('\t')
        if header is None:
            header = parts
            continue
        if len(parts) != len(header):
            raise ValueError('bad TSV row cols=%d: %s' % (len(parts), line[:120]))
        rows.append(dict(zip(header, parts)))
    return meta, rows


def check():
    errs = []
    src = io.open(os.path.join(ROOT, SRC_REL), encoding='utf-8').read()
    nlines, exp_rows, top = build_rows(src)
    if not os.path.exists(TSV):
        return ['partition_map.tsv missing'], nlines, top
    meta, rows = parse_tsv(io.open(TSV, encoding='utf-8').read())
    if meta.get('source_lines') != str(nlines):
        errs.append('source_lines drift: tsv=%s actual=%d (rerun --write after source change)'
                    % (meta.get('source_lines'), nlines))
    # 覆盖/顺序
    cur = 1
    total = 0
    for i, r in enumerate(rows):
        try:
            s, e, ln = int(r['start_line']), int(r['end_line']), int(r['lines'])
        except Exception:
            errs.append('row %d non-int range: %r' % (i, r))
            continue
        if s != cur:
            errs.append('row %d (%s) start=%d expected %d (gap/overlap)' % (i, r.get('partition'), s, cur))
        if e < s:
            errs.append('row %d (%s) end<start' % (i, r.get('partition')))
        if e - s + 1 != ln:
            errs.append('row %d (%s) lines=%d != end-start+1=%d' % (i, r.get('partition'), ln, e - s + 1))
        try:
            share = float(r['share_pct'])
            exp_share = round(ln * 100.0 / nlines, 2)
            if abs(share - exp_share) > 0.011:
                errs.append('row %d (%s) share_pct=%s expected %.2f' % (i, r.get('partition'), r['share_pct'], exp_share))
        except Exception:
            errs.append('row %d (%s) bad share_pct' % (i, r.get('partition')))
        total += ln
        cur = e + 1
    if cur != nlines + 1:
        errs.append('partition table ends at %d, expected %d' % (cur - 1, nlines))
    if total != nlines and not errs:
        errs.append('sum(lines)=%d != source_lines=%d' % (total, nlines))
    # 巨型函数逐项核对
    giants = [r for r in rows if r.get('kind') == 'giant_function']
    if len(giants) != TOP_N:
        errs.append('giant_function rows=%d expected %d' % (len(giants), TOP_N))
    exp_by_name = {f['name']: f for f in top}
    seen = set()
    for r in giants:
        nm = r.get('name')
        if nm not in exp_by_name:
            errs.append('giant %s not in recalculated top9' % nm)
            continue
        if nm in seen:
            errs.append('duplicate giant %s' % nm)
        seen.add(nm)
        f = exp_by_name[nm]
        if int(r['start_line']) != f['start'] or int(r['end_line']) != f['end'] or int(r['lines']) != f['lines']:
            errs.append('giant %s drift: tsv=%s-%s(%s) actual=%d-%d(%d)' % (
                nm, r['start_line'], r['end_line'], r['lines'], f['start'], f['end'], f['lines']))
    for nm in exp_by_name:
        if nm not in seen:
            errs.append('top9 giant missing in tsv: %s' % nm)
    return errs, nlines, top


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--write', action='store_true')
    a = ap.parse_args(argv)
    src = io.open(os.path.join(ROOT, SRC_REL), encoding='utf-8').read()
    if a.write:
        nlines, rows, top = build_rows(src)
        with open(TSV, 'w', encoding='utf-8', newline='\n') as f:
            f.write(render_tsv(nlines, rows))
        top_lines = sum(f['lines'] for f in top)
        print('PARTITION_MAP WROTE source_lines=%d top9_lines=%d top9_share=%.2f%% partitions=%d'
              % (nlines, top_lines, top_lines * 100.0 / nlines, len(rows)))
        return 0
    errs, nlines, top = check()
    if errs:
        print('PARTITION_MAP FAIL: %d' % len(errs))
        for e in errs:
            print('  - ' + e)
        return 1
    top_lines = sum(f['lines'] for f in top)
    print('PARTITION_MAP PASS source_lines=%d top9_lines=%d top9_share=%.2f%% top9=[%s]'
          % (nlines, top_lines, top_lines * 100.0 / nlines,
             ', '.join('%s:%d' % (f['name'], f['lines']) for f in top)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
