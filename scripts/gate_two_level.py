#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""gate_two_level —— G0-2 / G0-4 两级门槛（蓝图 2026-12-29 · 虾米）。

口径（蓝图 G0-2/G0-4）：
  * 一级红线门（硬阻断，永远不可降级）：peak hello≤64 / self≤512（阈值不放宽）；-O1/默认档逐字节 parity；
    -O2 --no-mid-all == -O1；自举收敛；--- `--zh-feat` FAIL=0 为入口唯一准绳（不写死 1844/1847 数字）。
  * 二级挂账（如 R6/R7 红锚）：必须有 owner + deadline；到期未清 → 自动升级为一等阻断（本脚本判 FAIL）。
  * 入口门 `--zh-feat` FAIL=0：二级挂账在期限内允许挂账（输出 WARN），不得改写为一级通过。
配置: scripts/two_level_gates.json
用法: python -X utf8 scripts/gate_two_level.py [--config ...] [--date YYYY-MM-DD] [--self-test]
退出码: 0 = PASS（红线门绿 + 无过期二级挂账）/ 1 = RED
"""
import argparse
import datetime
import io
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DEF_CFG = os.path.join(HERE, 'two_level_gates.json')

HARD_REQUIRED = {
    'peak_hello_mb_max': 64,
    'peak_self_mb_max': 512,
    'o1_byte_parity': True,
    'o2_no_mid_all_eq_o1': True,
    'bootstrap_converged': True,
    'entry_zh_feat_fail_zero': True,
}


def load_cfg(path):
    return json.load(io.open(path, encoding='utf-8'))


def check(cfg, today):
    bad = []
    warn = []
    hard = cfg.get('hard_gates', {})
    for k, v in HARD_REQUIRED.items():
        if k not in hard:
            bad.append('一级红线门缺项: %s' % k)
            continue
        if hard[k] != v:
            bad.append('一级红线门被改动/放宽: %s = %r（必须 %r；阈值不得放宽）' % (k, hard[k], v))
    if hard.get('entry_zh_feat_fail_zero') is not True:
        bad.append('入口门必须 = --zh-feat FAIL=0 唯一准绳')
    if hard.get('zh_feat_fixed_number'):
        bad.append('入口门不得写死数字（zh_feat_fixed_number 必须不存在/空）')
    bl = cfg.get('backlog', [])
    if not isinstance(bl, list):
        bad.append('backlog 必须为列表')
        bl = []
    for i, it in enumerate(bl):
        tag = it.get('id') or ('#%d' % (i + 1))
        cls = it.get('class')
        if cls not in ('level2',):
            bad.append('%s: class 必须 level2（一级红线不可入挂账）' % tag)
        if not it.get('owner'):
            bad.append('%s: 二级挂账缺 owner（认领人）' % tag)
        dl = it.get('deadline', '')
        try:
            d = datetime.date.fromisoformat(dl)
        except Exception:
            bad.append('%s: 二级挂账 deadline 非法: %r' % (tag, dl))
            continue
        if d < today and it.get('status', 'open') == 'open':
            bad.append('%s: 二级挂账过期未清（deadline=%s < today=%s）⟹ 自动升级为一等阻断' % (tag, dl, today.isoformat()))
        else:
            warn.append('%s: level2 open owner=%s deadline=%s（未过期，挂账）' % (tag, it.get('owner'), dl))
    return bad, warn


def selftest():
    today = datetime.date(2026, 12, 29)
    fails = []
    good = load_cfg(DEF_CFG)
    b, _ = check(good, today)
    if b:
        fails.append('基线配置不 PASS: %s' % b[:3])

    def must_red(tag, mut):
        cfg = json.loads(json.dumps(good))
        mut(cfg)
        b, _ = check(cfg, today)
        if not b:
            fails.append('self-test: %s 未判红' % tag)

    must_red('放宽峰值', lambda c: c['hard_gates'].__setitem__('peak_self_mb_max', 1024))
    must_red('缺红 lines', lambda c: c['hard_gates'].pop('o1_byte_parity'))
    must_red('入口写死数字', lambda c: c['hard_gates'].__setitem__('zh_feat_fixed_number', 1844))
    must_red('挂账缺owner', lambda c: c['backlog'][0].__setitem__('owner', ''))
    must_red('挂账过期', lambda c: c['backlog'][0].__setitem__('deadline', '2026-12-01'))
    must_red('红线入挂账', lambda c: c['backlog'][0].__setitem__('class', 'redline'))
    return fails


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--config', default=DEF_CFG)
    ap.add_argument('--date', default='')
    ap.add_argument('--self-test', action='store_true')
    a = ap.parse_args()
    if a.self_test:
        f = selftest()
        if f:
            print('== 两级门槛 self-test: FAIL ==')
            for x in f:
                print('  -', x)
            return 1
        print('== 两级门槛 self-test: PASS ==')
        return 0
    today = datetime.date.fromisoformat(a.date) if a.date else datetime.date.today()
    cfg = load_cfg(a.config)
    bad, warn = check(cfg, today)
    for w in warn:
        print('[WARN] ' + w)
    if bad:
        print('== 两级门槛判据: FAIL ==')
        for x in bad:
            print('  -', x)
        return 1
    print('== 两级门槛判据: PASS == (hard=6 项; level2 挂账=%d 项均未过期)' % len(cfg.get('backlog', [])))
    return 0


if __name__ == '__main__':
    sys.exit(main())
