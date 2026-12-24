# -*- coding: utf-8 -*-
"""复算语料闭环总数的唯一权威入口。

用法:
    python scripts/verify_corpus_totals.py            # 复算并断言
    python scripts/verify_corpus_totals.py --print    # 只打印表格

读 `_evidence/20261124_corpus_closure/logs/<当前世代>/` 下 13 份 perfile，
逐套统计并核对 FINAL_STATUS.md §0 记录的合计。任何不一致 → 非零退出。

设计要点（防「旧世代缓存」误报）:
  * 只从**一个**目录读，目录名由 FINAL_STATUS.md 里的 `钉 **XXXXXXXX**` 解析得到；
  * 不读任何 scratch / 兼容镜像目录（历史镜像已改名为 _HISTORICAL_*，不再参与取数）；
  * 打印每个目录的 sha256（perfile 拼接），便于跨机器对齐「是不是同一份」。
"""
import hashlib
import io
import os
import re
import sys
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_EV = os.path.join(ROOT, '_evidence', '20261124_corpus_closure')
SETS = ['lua', 'zlib', 'libpng', 'libjpeg', 'tcc', 'sqlite', 'redis', 'pg',
        'curl', 'cpython', 'openssl', 'ffmpeg', 'git']
KINDS = ['SAME', 'DIFF', 'BOTH-FAIL', 'EMPTY-OBJ', 'IR-UNIMPL']
PIN_KINDS = ['钉', 'pin']


def current_pin(status_path):
    st = io.open(status_path, encoding='utf-8-sig').read()
    # 优先「钉 **XXXX**」（旧世代口径），其次「pin **XXXX**」（新证据页口径）
    for pat in (r'钉 \*\*([0-9A-Fa-f]{8})\*\*', r'pin \*\*([0-9A-Fa-f]{8})\*\*'):
        m = re.search(pat, st)
        if m:
            return m.group(1).upper()
    raise SystemExit('%s 里找不到 `钉 **XXXXXXXX**` / `pin **XXXXXXXX**`' % status_path)


def recount(d):
    out = {}
    for s in SETS:
        p = os.path.join(d, '%s_perfile.log' % s)
        if not os.path.isfile(p):
            out[s] = None
            continue
        c = Counter()
        for line in io.open(p, encoding='utf-8', errors='replace'):
            w = line.split()
            # set-first（scan1 口径）与 KIND-first（旧转换）都接受
            k = w[0] if w and w[0] in KINDS else (w[2] if len(w) > 2 else '')
            if k in KINDS:
                c[k] += 1
        out[s] = c
    return out


def digest(d):
    h = hashlib.sha256()
    for s in SETS:
        p = os.path.join(d, '%s_perfile.log' % s)
        if os.path.isfile(p):
            h.update(io.open(p, 'rb').read())
    return h.hexdigest()[:16]


def main():
    import argparse
    ap = argparse.ArgumentParser(description='复算语料闭环总数（唯一权威入口）')
    ap.add_argument('--evidence', default=DEFAULT_EV, help='证据根目录（默认旧世代 20261124_corpus_closure）')
    ap.add_argument('--status', default=None, help='FINAL_STATUS.md 路径（默认 <evidence>/FINAL_STATUS.md）')
    ap.add_argument('--dir', dest='dir_', default=None, help='perfile 目录（默认 <evidence>/logs/scan_<pin>_full）')
    ap.add_argument('--pin', default=None, help='显式 pin（默认从 FINAL_STATUS.md 解析）')
    ap.add_argument('--print', dest='print_only', action='store_true', help='只打印表格，不核对')
    a = ap.parse_args()

    ev = os.path.abspath(a.evidence)
    status_path = a.status or os.path.join(ev, 'FINAL_STATUS.md')
    pin = (a.pin or current_pin(status_path)).upper()
    LOG = os.path.join(ev, 'logs')
    d = a.dir_ or os.path.join(LOG, 'scan_%s_full' % pin)
    if not os.path.isdir(d):
        raise SystemExit('缺当前世代目录: %s' % d)
    per = recount(d)
    tot = Counter()
    rows = []
    for s in SETS:
        c = per[s]
        if c is None:
            rows.append((s, '缺 perfile', '', '', '', '', ''))
            continue
        n = sum(c.values())
        tot.update(c)
        rows.append((s, n, c['SAME'], c['DIFF'], c['BOTH-FAIL'], c['EMPTY-OBJ'], c['IR-UNIMPL']))
    print('pin = %s' % pin)
    print('dir = %s' % os.path.relpath(d, ROOT))
    print('sha = %s  (13 份 perfile 拼接的 sha256 前 16 位)' % digest(d))
    print()
    print('%-9s %6s %6s %6s %8s %6s %8s' % ('套', '文件', 'SAME', 'DIFF', 'BOTH-FAIL', 'EMPTY', 'UNIMPL'))
    for r in rows:
        print('%-9s %6s %6s %6s %8s %6s %8s' % r)
    print('%-9s %6d %6d %6d %8d %6d %8d' % ('合计', sum(tot.values()), tot['SAME'], tot['DIFF'],
                                            tot['BOTH-FAIL'], tot['EMPTY-OBJ'], tot['IR-UNIMPL']))
    if a.print_only:
        return 0

    # 与 FINAL_STATUS §0 的合计行核对
    st = io.open(status_path, encoding='utf-8-sig').read()
    m = re.search(r'\| \*\*合计\*\* \| \*\*(\d+)\*\* \| \*\*(\d+)\*\* \| \*\*(\d+)\*\* \| \*\*(\d+)\*\* \| \*\*(\d+)\*\* \| \*\*(\d+)\*\* \|', st)
    if not m:
        raise SystemExit('[FAIL] FINAL_STATUS.md 里找不到 §0 合计行')
    want = tuple(int(x) for x in m.groups())
    got = (sum(tot.values()), tot['SAME'], tot['DIFF'], tot['BOTH-FAIL'], tot['EMPTY-OBJ'], tot['IR-UNIMPL'])
    if want != got:
        raise SystemExit('[FAIL] 合计不一致: FINAL_STATUS=%s 实际=%s' % (want, got))
    print('\n[PASS] 合计与 FINAL_STATUS §0 一致: %s' % (got,))
    closed = [s for s in SETS if per[s] is not None and per[s]['DIFF'] == 0
              and per[s]['BOTH-FAIL'] == 0 and per[s]['EMPTY-OBJ'] == 0 and per[s]['IR-UNIMPL'] == 0]
    print('[状态] 已闭环 %d/%d 套: %s' % (len(closed), len(SETS), ', '.join(closed) or '（无）'))
    print('[状态] 未闭环: %s' % ', '.join(s for s in SETS if s not in closed))
    return 0


if __name__ == '__main__':
    sys.exit(main())
