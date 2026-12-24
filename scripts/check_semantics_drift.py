# -*- coding: utf-8 -*-
"""check_semantics_drift.py — @SEM 语义真源漂移闸（G2.1 · 2026-12-20 · 虾米）

只读、漂移即红。
输入： ① 主源 srclib_jiayan/qcc_zh.jy 的 @SEM 声明块（唯一真源）
       ② scripts/semantics_manifest.json（落点清单；不含值 —— 不造第二份真源）
       ③ 各落点文件（生成块 + 固定落点）
判据： @SEM 命中 >=1 · 每个 key 有依据(#)且值在允许集 · 生成块 == 由 @SEM 重新生成 ·
       固定落点（锚41 / check_ir_rootfix_2344 / _SETTLED S-1 / 主源刀2344-fix）与值一致 ·
       主源之外源码不得手写 @SEM 声明。
反证： --selftest 翻转一个值 / 篡改一处落点 / 删依据，必须红。
用法:
  python -X utf8 scripts/check_semantics_drift.py
  python -X utf8 scripts/check_semantics_drift.py --selftest
  python -X utf8 scripts/check_semantics_drift.py --publish D:\\qcc_tmp\\_pub_wt
"""
import argparse
import io
import json
import os
import re
import sys

sys.stdout.reconfigure(encoding='utf-8')

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import gen_semantics as G  # noqa: E402

MANIFEST = os.path.join(HERE, 'semantics_manifest.json')
SELF = {'scripts/gen_semantics.py', 'scripts/check_semantics_drift.py'}
SCAN_DIRS = ('srclib', 'srclib_jiayan', 'tests', 'scripts', 'tools')
SCAN_EXTS = ('.c', '.h', '.jy', '.py', '.ps1')
DECL_RE = re.compile(r'^[ \t]*@SEM[ \t]+[A-Za-z_][A-Za-z0-9_]*[ \t]*=', re.M)


def _read(rel, overrides):
    if overrides and rel in overrides:
        return overrides[rel]
    return io.open(os.path.join(ROOT, rel), encoding='utf-8').read()


def check(overrides=None, sem_override=None, source_override=None, publish=None):
    """返回错误串列表（空 = 通过）。overrides: {relpath: text}；publish: publish 工作树目录。"""
    errs = []
    manifest = json.load(io.open(MANIFEST, encoding='utf-8'))
    src_path = os.path.join(ROOT, manifest['source'])
    try:
        src_text = source_override if source_override is not None else _read(manifest['source'], overrides)
        sem = sem_override if sem_override is not None else G.parse_sem_text(src_text)
    except ValueError as e:
        return [str(e)]

    if not sem:
        errs.append('no @SEM declaration in %s' % manifest['source'])
        return errs

    req = manifest['required_keys']
    for k in req:
        if k not in sem:
            errs.append('missing @SEM key=%s' % k)
    for k, item in sem.items():
        if k not in req:
            errs.append('unknown @SEM key=%s (not in manifest)' % k)
            continue
        if not item.get('reason'):
            errs.append('@SEM %s has no reason (# 依据) at line %s' % (k, item.get('line')))
        allowed = req[k]['allowed']
        if item['value'] not in allowed:
            errs.append('@SEM %s value=%r not in %r' % (k, item['value'], allowed))

    # ① 生成块：SUPPORT_MATRIX.md / tests/qcc/regress_union.c
    for rel, bids in manifest['generated_blocks'].items():
        p = os.path.join(ROOT, rel)
        if not os.path.exists(p) and not (overrides and rel in overrides):
            errs.append('landing file missing: %s' % rel)
            continue
        text = _read(rel, overrides)
        for bid in bids:
            exp = G.render_block(rel, bid, sem)
            if exp is None:
                errs.append('no renderer for block %s in %s' % (bid, rel))
                continue
            if G.find_block(text, bid) is None:
                errs.append('GEN block missing: %s#%s' % (rel, bid))
                continue
            act = G.read_block(text, bid)
            if act != exp:
                errs.append('GEN block drifted: %s#%s (key=%s value=%s)\n  expect: %s\n  actual: %s'
                            % (rel, bid, bid, sem.get(bid, {}).get('value', '?'), exp[:160], act[:160]))

    # ② 固定落点
    cs = sem.get('char_signedness', {}).get('value', '?')
    for fl in manifest.get('fixed_landings', []):
        if fl['key'] != 'char_signedness':
            continue
        rel, kind = fl['path'], fl['kind']
        p = os.path.join(ROOT, rel)
        if not os.path.exists(p) and not (overrides and rel in overrides):
            errs.append('fixed landing missing: %s (%s)' % (rel, kind))
            continue
        t = _read(rel, overrides)
        if kind == 'anchor41':
            if cs == 'signed':
                if not ('本锚要求 qcc 与 gcc 一致' in t and 'signed' in t):
                    errs.append('fixed landing anchor41 disagrees with char_signedness=signed')
            else:
                if 'SEM_UNSIGNED_EXPECTED' not in t:
                    errs.append('fixed landing anchor41 must be revised/exempted for char_signedness=%s' % cs)
        elif kind == 'rootfix2344':
            keys = ('char_ptr_param_sign', 'char_scalar_param_sign', 'char_ptr_global_sign')
            if cs == 'signed':
                miss = [k for k in keys if k not in t]
                if miss:
                    errs.append('fixed landing rootfix2344 missing signed probes: %s' % ','.join(miss))
            else:
                if 'SEM_UNSIGNED_EXPECTED' not in t:
                    errs.append('fixed landing rootfix2344 must be revised for char_signedness=%s' % cs)
        elif kind == 'settled_s1':
            line = ''
            for l in t.splitlines():
                if l.startswith('| **S-1** |'):
                    line = l
                    break
            if not line:
                errs.append('fixed landing settled_s1: S-1 row not found in %s' % rel)
            else:
                if ('定案 %s' % cs) not in line:
                    errs.append('fixed landing settled_s1 disagrees: wants "定案 %s"' % cs)
                if ('@SEM char_signedness = %s' % cs) not in line:
                    errs.append('fixed landing settled_s1 missing "@SEM char_signedness = %s"' % cs)
        elif kind == 'source_fix_2344':
            if cs == 'signed':
                if not ('刀2344-fix' in t and '裸 char 默认 signed' in t):
                    errs.append('fixed landing source_fix_2344: main source lacks signed 刀2344-fix marker')
            else:
                if '裸 char 默认 unsigned' not in t:
                    errs.append('fixed landing source_fix_2344: main source lacks unsigned marker for %s' % cs)
        else:
            errs.append('unknown fixed landing kind=%s' % kind)

    # ③ 主源之外源码不得手写 @SEM 声明（一处可写）
    if overrides is None:
        for d in SCAN_DIRS:
            base = os.path.join(ROOT, d)
            if not os.path.isdir(base):
                continue
            for dp, dn, fn in os.walk(base):
                dn[:] = [x for x in dn if not x.startswith('_') and x != '__pycache__']
                for f in fn:
                    if not f.endswith(SCAN_EXTS):
                        continue
                    p = os.path.join(dp, f)
                    rel = os.path.relpath(p, ROOT).replace('\\', '/')
                    if rel == manifest['source'] or rel in SELF:
                        continue
                    try:
                        t = io.open(p, encoding='utf-8', errors='ignore').read()
                    except Exception:
                        continue
                    if DECL_RE.search(t):
                        errs.append('@SEM declaration outside single source: %s' % rel)

    # ④ publish 对外线（可选）
    if publish:
        pub_path = os.path.join(publish, 'SUPPORT_MATRIX.md')
        if not os.path.exists(pub_path):
            errs.append('publish SUPPORT_MATRIX.md missing: %s' % pub_path)
        else:
            pt = io.open(pub_path, encoding='utf-8').read()
            for bid in manifest.get('publish_blocks', []):
                exp = G.render_block('SUPPORT_MATRIX.md', bid, sem)
                if G.find_block(pt, bid) is None:
                    errs.append('publish GEN block missing: %s' % bid)
                    continue
                act = G.read_block(pt, bid)
                if act != exp:
                    errs.append('publish GEN block drifted: %s\n  expect: %s\n  actual: %s'
                                % (bid, exp[:160], act[:160]))

    return errs


def selftest():
    """反证：篡改/翻转后必须红。"""
    fails = []
    base = check()
    if base:
        fails.append('baseline should pass but got: %s' % base[:5])
        return fails

    sem = G.parse_source()
    # 1) 翻 char_signedness 值 → 生成块/固定落点必须红
    s2 = {k: dict(v) for k, v in sem.items()}
    s2['char_signedness']['value'] = 'unsigned' if sem['char_signedness']['value'] == 'signed' else 'signed'
    e = check(sem_override=s2)
    if not e or not any('char_signedness' in x for x in e):
        fails.append('selftest: flipping char_signedness did not go red')
    # 2) 翻 pointer_width → SUPPORT_MATRIX pointer 块必须红
    s3 = {k: dict(v) for k, v in sem.items()}
    s3['pointer_width']['value'] = '4' if sem['pointer_width']['value'] == '8' else '8'
    e = check(sem_override=s3)
    if not any('pointer_width' in x for x in e):
        fails.append('selftest: flipping pointer_width did not go red')
    # 3) 删依据 → 必须红
    s4 = {k: dict(v) for k, v in sem.items()}
    s4['int_width']['reason'] = ''
    e = check(sem_override=s4)
    if not any('no reason' in x for x in e):
        fails.append('selftest: removing reason did not go red')
    # 4) 篡改 SUPPORT_MATRIX 文本（有符号→无符号）
    sm = io.open(os.path.join(ROOT, 'SUPPORT_MATRIX.md'), encoding='utf-8').read()
    sm2 = sm.replace('**有符号**', '**无符号**', 1)
    if sm2 == sm:
        fails.append('selftest: SUPPORT_MATRIX has no "**有符号**" to tamper')
    else:
        e = check(overrides={'SUPPORT_MATRIX.md': sm2})
        if not any('GEN block drifted' in x for x in e):
            fails.append('selftest: tampering SUPPORT_MATRIX did not go red')
    # 5) 篡改 regress_union 守卫方向
    ru = io.open(os.path.join(ROOT, 'tests/qcc/regress_union.c'), encoding='utf-8').read()
    ru2 = ru.replace('gu.c[0] >= 0', 'gu.c[0] < 0', 1)
    if ru2 == ru:
        fails.append('selftest: regress_union has no signed guard to tamper')
    else:
        e = check(overrides={'tests/qcc/regress_union.c': ru2})
        if not any('GEN block drifted' in x for x in e):
            fails.append('selftest: tampering regress_union did not go red')
    # 6) 主源删掉 @SEM → 必须红
    src = io.open(os.path.join(ROOT, G.SOURCE_REL), encoding='utf-8').read()
    src2 = re.sub(r'^[ \t]*@SEM[ \t]+.*$', '', src, flags=re.M)
    if src2 == src:
        fails.append('selftest: main source has no @SEM line to remove')
    else:
        e = check(source_override=src2)
        if not any('@SEM' in x or 'missing @SEM' in x for x in e):
            fails.append('selftest: removing @SEM from source did not go red')
    return fails


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--selftest', action='store_true')
    ap.add_argument('--publish', default=None)
    args = ap.parse_args(argv)
    if args.selftest:
        fails = selftest()
        if fails:
            print('SEM_SELFTEST FAIL: %d' % len(fails))
            for f in fails:
                print('  - ' + f)
            return 1
        print('SEM_SELFTEST PASS (flip value / drop reason / tamper docs+anchor / remove @SEM all go red)')
        return 0
    errs = check(publish=args.publish)
    if errs:
        print('SEM_DRIFT FAIL: %d' % len(errs))
        for e in errs:
            print('  - ' + e)
        return 1
    sem = G.parse_source()
    print('SEM_DRIFT PASS keys=%d char_signedness=%s pointer_width=%s int_width=%s volatile=%s atomic=%s restrict=%s'
          % (len(sem), sem['char_signedness']['value'], sem['pointer_width']['value'],
             sem['int_width']['value'], sem['volatile']['value'], sem['atomic']['value'],
             sem['restrict']['value']))
    return 0


if __name__ == '__main__':
    sys.exit(main())
