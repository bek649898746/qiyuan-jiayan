#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""check_ir_postdom —— M-30 后支配树（post-dominator / ipdom）判据（SSA 形态补齐）。

读真实 `QCC_DUMP=ir` dump（探针 kw3_a / kw3_b：多函数、基本块 > 2）：
  1. `IR 后支配树 (迭代 ipdom · 块数=N · 后可达=M · 未定=K)` 段存在，K=0，行数 == N；
  2. 独立从 块表（后继集/后继数/函号）+ 支配树行（idom>=0 => 可达）复算：
       - 后可达集合（出口块 = 可达 && 函号!=0 && 后继数==0；反向 BFS）必须与 dump 逐块一致；
       - ipdom 与深度按同一模型独立复算，必须与 dump 的 `后支[i] ipdom= 深=` 逐行相等
         （不是永绿占位：真实值必须与复算相等）；
  3. 结构断言：后可达块 ipdom ∈ {-2} ∪ [0,N)；-2 => 深 1；自身 => 深 0（出口根）；
     其余 深 == 深[ipdom]+1 且同函数；ipdom 链有限步到根或 -2；非后可达块 ipdom=-1/深=-1；
  4. 负例（同一 verify 必须判红）：ipdom 越界 / 深度不一致 / 后可达块改成 ipdom=-1；
  5. 基本块 > 2 且至少一个函数 > 2 块；`未定=0`；
  6. 零产物影响：加/不加 QCC_DUMP=ir，产物 SHA256 相同。

用法: python -X utf8 scripts/check_ir_postdom.py [--cc qcc_zh_seed.exe]
退出码: 0 = PASS / 1 = RED
"""
import argparse
import hashlib
import os
import re
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from qcc_tmp import tmp_dir  # noqa: E402

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROBE = os.path.join(REPO, 'scripts', 'probe')

BLK = re.compile(r'  块\[(\d+)\] 始=(-?\d+) 终一=(-?\d+) 后继数=(\d+) 后继0=(-?\d+) 回边=(\d+) 首控式=(\d+) '
                 r'前驱数=(\d+) 前驱0=(-?\d+) 后继1=(-?\d+) 断目标=(-?\d+) 继续目标=(-?\d+) 函号=(\d+)')
SUCC = re.compile(r'  块\[(\d+)\].*后继集=([-\d,]+)')
DOM = re.compile(r'  支\[(\d+)\] idom=(-?\d+) 深=(-?\d+) 函号=(\d+)')
PD = re.compile(r'  后支\[(\d+)\] ipdom=(-?\d+) 深=(-?\d+) 函号=(-?\d+)')
PDH = re.compile(r'IR 后支配树 \(迭代 ipdom · 块数=(\d+) · 后可达=(\d+) · 未定=(\d+)\)')


def dec(b):
    for enc in ('utf-8', 'gbk'):
        try:
            return b.decode(enc)
        except UnicodeDecodeError:
            pass
    return b.decode('utf-8', 'replace')


def run(args, cwd, env=None):
    e = dict(os.environ)
    if env:
        e.update(env)
    r = subprocess.run(args, cwd=cwd, capture_output=True, env=e)
    return r.returncode, dec((r.stdout or b'') + (r.stderr or b''))


def sha(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for c in iter(lambda: f.read(1 << 20), b''):
            h.update(c)
    return h.hexdigest()


def model(blocks, reach):
    """独立复算后支配模型（与编译器 M-30 语义一致，但独立实现）。

    blocks[b] = dict(ns=后继数, succ=[...], fn=函号)
    reach = 可达块集合（支配树 idom>=0）
    returns (postreach, ipdom, depth)
    """
    n = len(blocks)
    post = [-1] * n
    dep = [-1] * n
    pr = [False] * n
    q = []
    for b in range(n):
        if b in reach and blocks[b]['fn'] != 0 and blocks[b]['ns'] == 0:
            pr[b] = True
            post[b] = b
            dep[b] = 0
            q.append(b)
    preds = [[] for _ in range(n)]
    for b in range(n):
        for s in blocks[b]['succ']:
            if 0 <= s < n:
                preds[s].append(b)
    i = 0
    while i < len(q):
        cur = q[i]
        i += 1
        for p in preds[cur]:
            if p in reach and not pr[p]:
                pr[p] = True
                q.append(p)

    def inter(a, b):
        if a == -2 or b == -2:
            return -2
        r = 0
        while a != b and r < n:
            r += 1
            if a < 0 or b < 0:
                return -2
            if post[a] < 0 or post[b] < 0:
                return -2
            if post[a] == a and post[b] == b:
                return -2
            if post[a] == a:
                b = post[b]
            elif post[b] == b:
                a = post[a]
            elif a > b:
                a = post[a]
            else:
                b = post[b]
        if a == b and a >= 0:
            return a
        return -2

    changed = True
    rounds = 0
    while changed and rounds < 64:
        changed = False
        rounds += 1
        for b in range(n):
            if not pr[b] or post[b] == b:
                continue
            new = -1
            for s in blocks[b]['succ']:
                if s < 0 or s >= n or not pr[s]:
                    continue
                cp = post[s]
                if cp == -1:   # -1 = 未定; -2 = 虚拟出口根(已定)
                    continue
                if new == -1:
                    new = cp
                elif new != -2 or cp != -2:
                    new = inter(new, cp)
            if new != -1 and post[b] != new:
                post[b] = new
                changed = True
    for b in range(n):
        if not pr[b]:
            dep[b] = -1
            continue
        if post[b] == -2:
            dep[b] = 1
        elif post[b] < 0:
            dep[b] = -1
        elif post[b] == b:
            dep[b] = 0
        else:
            x, step = b, 0
            while post[x] >= 0 and post[x] != x and step < n:
                step += 1
                x = post[x]
            if post[x] == -2:
                dep[b] = step + 1
            elif post[x] == x:
                dep[b] = step
            else:
                dep[b] = -1
    return pr, post, dep


def parse_and_verify(text):
    """独立验证：返回 (bad列表, stats dict)。纯函数，负例直接喂篡改文本。"""
    bad = []
    mh = PDH.search(text)
    if not mh:
        return ['缺 IR 后支配树 段'], {}
    n, mreach, und = int(mh.group(1)), int(mh.group(2)), int(mh.group(3))
    if n <= 0:
        bad.append('块数=0')
    if und != 0:
        bad.append('未定=%d' % und)

    blocks = {}
    for m in BLK.finditer(text):
        v = [int(x) for x in m.groups()]
        blocks[v[0]] = dict(ns=v[3], succ=[], fn=v[12])
    for m in SUCC.finditer(text):
        bid = int(m.group(1))
        if bid in blocks:
            blocks[bid]['succ'] = [int(x) for x in m.group(2).split(',') if int(x) >= 0]
    if len(blocks) != n:
        bad.append('块行 %d != 块数 %d' % (len(blocks), n))
    fn_of = {b: v['fn'] for b, v in blocks.items()}

    dom_rows = [(int(a), int(b), int(c), int(d)) for a, b, c, d in DOM.findall(text)]
    reach = {a for a, b, c, d in dom_rows if b >= 0}

    rows = [(int(a), int(b), int(c), int(d)) for a, b, c, d in PD.findall(text)]
    if len(rows) != n:
        bad.append('后支行 %d != 块数 %d' % (len(rows), n))
    ipd = {a: b for a, b, c, d in rows}
    dep = {a: c for a, b, c, d in rows}
    pd_fn = {a: d for a, b, c, d in rows}

    # 独立复算
    pr, mp, md = model(blocks, reach)
    cnt_pr = sum(1 for b in range(n) if pr[b])
    if cnt_pr != mreach:
        bad.append('后可达 计数 %d != 复算 %d' % (mreach, cnt_pr))
    for b in range(n):
        if b not in ipd:
            continue
        got_pr = (ipd[b] != -1 or dep[b] != -1)
        if got_pr != pr[b]:
            bad.append('后支[%d] 后可达 行=%s 复算=%s' % (b, got_pr, pr[b]))
            continue
        if not pr[b]:
            if ipd[b] != -1 or dep[b] != -1:
                bad.append('后支[%d] 非后可达 ipdom=%d 深=%d != -1' % (b, ipd[b], dep[b]))
            continue
        if mp[b] != ipd[b] or md[b] != dep[b]:
            bad.append('后支[%d] ipdom/深=(%d,%d) != 复算(%d,%d)' % (b, ipd[b], dep[b], mp[b], md[b]))
        # 结构断言
        v = ipd[b]
        if v < -2 or v >= n:
            bad.append('后支[%d] ipdom=%d 越界' % (b, v))
        elif v == b:
            if dep[b] != 0:
                bad.append('后支[%d] 根 深=%d != 0' % (b, dep[b]))
        elif v == -2:
            if dep[b] != 1:
                bad.append('后支[%d] 虚拟根 深=%d != 1' % (b, dep[b]))
        else:
            if pd_fn.get(v) != pd_fn[b]:
                bad.append('后支[%d] ipdom=%d 跨函数' % (b, v))
            if dep[b] != dep[v] + 1:
                bad.append('后支[%d] 深=%d != 深[ipdom=%d]+1' % (b, dep[b], v))
            x, step = b, 0
            while x in ipd and ipd[x] >= 0 and ipd[x] != x and step <= n:
                x = ipd[x]
                step += 1
            if ipd.get(x) not in (x, -2):
                bad.append('后支[%d] ipdom 链断/成环' % b)
    stats = dict(n=n, mreach=mreach, cnt_pr=cnt_pr, und=und,
                 multi_fn=max((sum(1 for b in range(n) if fn_of.get(b) == f) for f in set(fn_of.values())), default=0),
                 n_fn=len(set(fn_of.values())),
                 n_vroot=sum(1 for b in range(n) if ipd.get(b) == -2))
    return bad, stats


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(REPO, 'qcc_zh_seed.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(REPO, a.cc)
    w = tmp_dir('qcc_irpostdom')
    bad = []
    stats = {}

    for name in ('kw3_a', 'kw3_b'):
        src = os.path.join(PROBE, name + '.c')
        rc, out = run([cc, src, '-o', os.path.join(w, name + '.exe')], w,
                      env={'QCC_DUMP': 'ir', 'QCC_RT_PATH': os.path.join(REPO, 'srclib', 'qcc_rt.c')})
        if rc != 0:
            print('[RED] %s 编译失败 rc=%d' % (name, rc))
            bad.append(name + '-compile')
            continue
        fails, st = parse_and_verify(out)
        stats[name] = st
        extra = []
        if st.get('n', 0) <= 2:
            extra.append('基本块数=%d <= 2' % st.get('n', 0))
        if st.get('multi_fn', 0) <= 2:
            extra.append('最大函数块数=%d <= 2' % st.get('multi_fn', 0))
        if st.get('n_vroot', 0) <= 0 and name == 'kw3_a':
            pass  # 单出口函数合法；不强制必须有 -2
        fails = fails + extra
        print('%s %s 后支配树 | 块=%s 后可达=%s 函数=%s 最大函数块=%s 虚拟根=%s | %s' % (
            'PASS' if not fails else 'FAIL', name, st.get('n'), st.get('mreach'),
            st.get('n_fn'), st.get('multi_fn'), st.get('n_vroot'),
            '绿' if not fails else '; '.join(fails[:3])))
        if fails:
            bad.append(name)

    rc, out = run([cc, os.path.join(PROBE, 'kw3_a.c'), '-o', os.path.join(w, 'neg.exe')], w,
                  env={'QCC_DUMP': 'ir', 'QCC_RT_PATH': os.path.join(REPO, 'srclib', 'qcc_rt.c')})
    text = out
    rows = PD.findall(text)
    if len(rows) < 2:
        print('[RED] 负例 setup：后支行不足')
        bad.append('neg-setup')
    else:
        m0 = PD.search(text)
        n = int(PDH.search(text).group(1))
        # 负例 1：ipdom 越界
        t1 = text[:m0.start()] + '  后支[%s] ipdom=%d 深=%s 函号=%s' % (
            m0.group(1), n + 9, m0.group(3), m0.group(4)) + text[m0.end():]
        ok1 = bool(parse_and_verify(t1)[0])
        print('%s 负例：ipdom 越界 -> verifier %s' % ('PASS' if ok1 else 'FAIL', '判红' if ok1 else '仍绿'))
        if not ok1:
            bad.append('neg-oob')
        # 负例 2：深度不一致（挑一个 ipdom>=0 且 ipdom!=自身的行，改深）
        pick = next((m for m in PD.finditer(text)
                     if int(m.group(2)) >= 0 and int(m.group(2)) != int(m.group(1))), None)
        if pick is None:
            bad.append('neg-depth-setup')
        else:
            t2 = text[:pick.start()] + '  后支[%s] ipdom=%s 深=%d 函号=%s' % (
                pick.group(1), pick.group(2), int(pick.group(3)) + 7, pick.group(4)) + text[pick.end():]
            ok2 = bool(parse_and_verify(t2)[0])
            print('%s 负例：深度不一致 -> verifier %s' % ('PASS' if ok2 else 'FAIL', '判红' if ok2 else '仍绿'))
            if not ok2:
                bad.append('neg-depth')
        # 负例 3：后可达块改成 ipdom=-1（未定）
        pick3 = next((m for m in PD.finditer(text)
                      if int(m.group(2)) != -1 or int(m.group(3)) != -1), None)
        if pick3 is None:
            bad.append('neg-unset-setup')
        else:
            t3 = text[:pick3.start()] + '  后支[%s] ipdom=-1 深=-1 函号=%s' % (
                pick3.group(1), pick3.group(4)) + text[pick3.end():]
            ok3 = bool(parse_and_verify(t3)[0])
            print('%s 负例：后可达->未定 -1 -> verifier %s' % ('PASS' if ok3 else 'FAIL', '判红' if ok3 else '仍绿'))
            if not ok3:
                bad.append('neg-unset')

    # 零产物影响
    rc1, _ = run([cc, os.path.join(PROBE, 'kw3_a.c'), '-o', os.path.join(w, 'p1.exe')], w,
                 env={'QCC_RT_PATH': os.path.join(REPO, 'srclib', 'qcc_rt.c')})
    rc2, _ = run([cc, os.path.join(PROBE, 'kw3_a.c'), '-o', os.path.join(w, 'p2.exe')], w,
                 env={'QCC_RT_PATH': os.path.join(REPO, 'srclib', 'qcc_rt.c'), 'QCC_DUMP': 'ir'})
    if rc1 != 0 or rc2 != 0:
        bad.append('product-compile')
        print('[RED] 零产物影响：编译 rc=%d/%d' % (rc1, rc2))
    else:
        ok = sha(os.path.join(w, 'p1.exe')) == sha(os.path.join(w, 'p2.exe'))
        print('%s 零产物影响（dump 不改 SHA）' % ('PASS' if ok else 'FAIL'))
        if not ok:
            bad.append('product')

    shutil.rmtree(w, ignore_errors=True)
    print('== 后支配树判据: %s ==' % ('PASS' if not bad else 'FAIL (%s)' % ','.join(bad)))
    return 0 if not bad else 1


if __name__ == '__main__':
    sys.exit(main())
