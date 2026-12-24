# -*- coding: utf-8 -*-
"""check_d2_map —— D2 锚↔机制映射表与零锚确权闸 (2026-12-19)."""
import io, os, re, glob, sys
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TSV = os.path.join(ROOT, 'scripts', '_anchor_mech_map.tsv')
CONF = os.path.join(ROOT, 'tools', 'err_anchors', 'zero_anchor_mech_confirm.md')
MAP = os.path.join(ROOT, 'manual', '机制特性实现表.md')

def main():
    ok = True
    anchors = sorted(os.path.basename(p) for p in glob.glob(os.path.join(ROOT, 'scripts', 'feat_zh_*.c')))
    rows = []
    for line in io.open(TSV, encoding='utf-8', errors='replace'):
        if line.startswith('#') or line.startswith('anchor\t'):
            continue
        p = line.rstrip('\n').split('\t')
        if len(p) >= 3:
            rows.append(p)
    seen = set(r[0] for r in rows)
    missing = [a for a in anchors if a not in seen]
    bad_reason = [r[0] for r in rows if not r[2].strip()]
    bad_mech = [r[1] for r in rows if not (r[1] == '-' or (r[1].isdigit() and 1 <= int(r[1]) <= 291))]
    hit = set(int(r[1]) for r in rows if r[1].isdigit())
    mechs = {}
    for line in io.open(MAP, encoding='utf-8', errors='replace'):
        m = re.match(r'^\|\s*(\d+)\s*\|([^|]*)\|', line)
        if m and 1 <= int(m.group(1)) <= 291:
            mechs[int(m.group(1))] = m.group(2).strip()
    conf_txt = io.open(CONF, encoding='utf-8', errors='replace').read() if os.path.exists(CONF) else ''
    zero = [n for n in range(1, 292) if n not in hit]
    conf_nums = set(int(x) for x in re.findall(r'^\|\s*(\d+)\s*\|', conf_txt, re.M))
    print('映射行数=%d 锚=%d 覆盖锚=%d 缺锚=%d 空理由=%d 非法mech=%d' % (len(rows), len(anchors), len(seen & set(anchors)), len(missing), len(bad_reason), len(bad_mech)))
    print('机制命中=%d/291 零锚机制=%d 确权表行=%d 缺确权=%s' % (len(hit), len(zero), len(conf_nums), [n for n in zero if n not in conf_nums]))
    if missing or bad_reason or bad_mech or (len(mechs) != 291) or any(n not in conf_nums for n in zero):
        ok = False
    print('=== D2 映射/零锚确权: %s ===' % ('PASS' if ok else 'FAIL'))
    return 0 if ok else 1

if __name__ == '__main__':
    sys.exit(main())
