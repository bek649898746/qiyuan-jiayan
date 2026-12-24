# -*- coding: utf-8 -*-
"""check_mech_depth_goal.py — R3 一致深 验收判据（可复算）.
用法: python -X utf8 scripts/check_mech_depth_goal.py
判定（基线 = _evidence/20261219_mech_depth_round2/depth_after.tsv，目标起点 E1CDB902）:
  1) 291 项机制 S3=0 且 S4=0；
  2) 非定案 258 项中除诚实 W4=0 保留限制 {86,130,177,262}（S2，W2=1/W4=0，无独立主源实现标识符）外全部 S1+；
  3) S0 数量不低于基线 11；全表任何机制项 tier/W1/W2/W4 不倒退；
  4) 无零锚（total=0 项数为 0）。
退出码 0 = 全过；1 = 有失败（打印逐项失败原因）。
"""
import io, os, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = os.path.join(ROOT, '_evidence', '20261219_mech_depth_round2', 'depth_after.tsv')
TMP = os.path.join(os.environ.get('TEMP', '.'), 'mech_depth_goal_check.tsv')
ORDER = {'S0': 0, 'S1': 1, 'S2': 2, 'S3': 3, 'S4': 4}

def load(path):
    lines = io.open(path, encoding='utf-8').read().splitlines()
    hdr = lines[0].split('\t')
    rows = {}
    for l in lines[1:]:
        p = l.split('\t')
        if len(p) == len(hdr):
            rows[int(p[0])] = {hdr[i]: p[i] for i in range(len(hdr))}
    return rows

def main():
    r = subprocess.run([sys.executable, '-X', 'utf8', os.path.join(ROOT, 'scripts', 'mech_depth_census.py'), '--out', TMP],
                       cwd=ROOT, capture_output=True)
    if r.returncode != 0:
        print('FAIL: census rc=%d' % r.returncode)
        print((r.stdout + r.stderr).decode('utf-8', 'replace')[-800:])
        return 1
    after = load(TMP)
    before = load(BASE)
    bad = []
    if len(after) != 291:
        bad.append('mechanisms=%d != 291' % len(after))
    s3 = [n for n, x in after.items() if x['tier'] == 'S3']
    s4 = [n for n, x in after.items() if x['tier'] == 'S4']
    zero = [n for n, x in after.items() if x['total'] == '0']
    if s3: bad.append('S3=%d %s' % (len(s3), sorted(s3)[:10]))
    if s4: bad.append('S4=%d %s' % (len(s4), sorted(s4)[:10]))
    if zero: bad.append('zero_anchor=%d %s' % (len(zero), sorted(zero)[:10]))
    non = [n for n, x in after.items() if x['dingan'] == '0']
    HONEST_W4_0 = {86: '哨兵错误值(语义由错误可空三态tag承担)', 130: '类型相等判定(内部概念)',
                   177: '类型级编程(★陈旧反证)', 262: '范围运算符..(词法层拒绝)'}
    not_s1 = [n for n in non if after[n]['tier'] not in ('S0', 'S1')]
    if len(non) != 258: bad.append('non-dingan=%d != 258' % len(non))
    unexpected = [n for n in not_s1 if n not in HONEST_W4_0]
    if unexpected: bad.append('non-dingan not S1+ (unexpected): %d %s' % (len(unexpected), sorted(unexpected)[:15]))
    for n in sorted(HONEST_W4_0):
        if after[n]['tier'] != 'S2': bad.append('#%d honest W4=0 must be S2 got %s' % (n, after[n]['tier']))
        if after[n]['W2'] != '1': bad.append('#%d honest W4=0 lacks genuine W2' % n)
        if after[n]['W4'] != '0': bad.append('#%d honest W4=0 but W4=%s' % (n, after[n]['W4']))
    s0a = sum(1 for x in after.values() if x['tier'] == 'S0')
    s0b = sum(1 for x in before.values() if x['tier'] == 'S0')
    if s0a < s0b or s0a < 11: bad.append('S0 %d < baseline %d' % (s0a, max(s0b, 11)))
    for n in sorted(before):
        if n not in after: bad.append('missing #%d' % n); continue
        if ORDER[after[n]['tier']] > ORDER[before[n]['tier']]:
            bad.append('#%d tier %s->%s 倒退' % (n, before[n]['tier'], after[n]['tier']))
        for c in ('W1', 'W2', 'W4'):
            if before[n][c] == '1' and after[n][c] == '0':
                bad.append('#%d %s 1->0 倒退' % (n, c))
    from collections import Counter
    print('tiers after:', dict(sorted(Counter(x['tier'] for x in after.values()).items())))
    print('S0=%d S1=%d S2=%d S3=%d S4=%d zero_anchor=%d non_dingan_S2_honest=%d' % (
        s0a, sum(1 for x in after.values() if x['tier'] == 'S1'),
        sum(1 for x in after.values() if x['tier'] == 'S2'), len(s3), len(s4), len(zero), len(not_s1)))
    if bad:
        for b in bad[:30]: print('FAIL:', b)
        print('== 一致深目标验收: FAIL (%d 处) ==' % len(bad))
        return 1
    print('== 一致深目标验收: PASS ==')
    return 0

if __name__ == '__main__':
    sys.exit(main())
