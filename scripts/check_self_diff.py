#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""check_self_diff.py — S-8 自差维度: 甲言自己 `-O0` 档 vs `-Opt` 档 同语料输出对比 (零外部依赖).

来源: D1605 S-8 / D1602 大19 (「2,275 语料 DIFF 8 归因分两类」).
口径:
  · `-O0` 档编译器 = 默认自举链产物 (--cc, 如 qcc_zh_seed.exe);
  · `-Opt` 档编译器 = 同一主源经 `-S` → `opt_zh --peep-only` → `asm_zh` 重链产物 (--opt-cc);
  · 对同一语料各做 legacy/IR 两路 `-c`, 得 4 个 .o sha256:
        O0-L  O0-I  Opt-L  Opt-I
  · 归类 (只按 sha 相等关系, 不依赖外部 gcc):
        ALL_SAME            四路同 (两档 x 两路 完全一致)
        CROSS_TIER_DIFF     两路各自同 (O0-L==O0-I 且 Opt-L==Opt-I) 但 O0 与 Opt 产物不同
        BOTH_TIER_DIFF      类A: O0 与 Opt 两档都是 legacy!=IR (与优化档无关)
        O0_ONLY_DIFF        类B: 仅 -O0 档 legacy!=IR (Opt 档两路一致)
        OPT_ONLY_DIFF       类B: 仅 -Opt 档 legacy!=IR (O0 档两路一致)
        FAIL                任一路编译失败 (列出 rc)
  · 语料 flags 复用 scripts/_r790_scan.py 的 SETS (逐套 口径, 与 scan13 全量同源).

默认 targets = 12-23 全量 12 条两路异常 (8 DIFF + 3 LEG-FAIL + 1 IR-FAIL) 的 (套, 相对路径).
`--all-2way` 可对 13 套全量语料跑两档 legacy 自差 (O0-L vs Opt-L).

用法:
  python -X utf8 scripts/check_self_diff.py --cc qcc_zh_seed.exe --opt-cc <selfopt.exe> [--json out.json]
  python -X utf8 scripts/check_self_diff.py --cc qcc_zh_seed.exe --opt-cc <selfopt.exe> --all-2way --jobs 4
退出码: 0 = 跑完并写出归类 (量具判据: 默认 target 模式要求全部归类非异常); 2 = 环境问题
"""
from qcc_codegen import ENV_VAR as _QCGEN
import argparse, hashlib, io, json, os, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

DEFAULT_TARGETS = [
    # 12-23 隔离全量第三轮 (HEAD f49ae46f3): SAME 2040 / DIFF 8 / LEG-FAIL 3 / IR-FAIL 1
    ('zlib', 'inftrees.c', 'DIFF'),
    ('libpng', 'pngrtran.c', 'DIFF'),
    ('cpython', 'Python/compile.c', 'DIFF'),
    ('ffmpeg', 'libavformat/avc.c', 'DIFF'),
    ('ffmpeg', 'libavformat/nutenc.c', 'DIFF'),
    ('ffmpeg', 'libavformat/rtmpproto.c', 'DIFF'),
    ('ffmpeg', 'libavformat/utils.c', 'DIFF'),
    ('ffmpeg', 'libavfilter/vf_bm3d.c', 'DIFF'),
    ('tcc', 'tcc.c', 'LEG-FAIL'),
    ('tcc', 'tccgen.c', 'LEG-FAIL'),
    ('cpython', 'Objects/bytesobject.c', 'LEG-FAIL'),
    ('cpython', 'Objects/bytes_methods.c', 'IR-FAIL'),
]


def load_sets():
    src = io.open(os.path.join(ROOT, 'scripts', '_r790_scan.py'), encoding='utf-8').read()
    i = src.find('SETS = {')
    d = 0
    end = len(src)
    for j in range(i + len('SETS = '), len(src)):
        if src[j] == '{':
            d += 1
        elif src[j] == '}':
            d -= 1
            if d == 0:
                end = j + 1
                break
    ns = {'os': os, 'C': None}
    seg = src[:end]
    # SETS 里的 C/GIT/QJ 依赖: 取 _r790_scan.py 顶部赋值
    for line in src.splitlines():
        if line.startswith('C = ') or line.startswith('GIT = ') or line.startswith('QJ = ') or line.startswith('S = '):
            try:
                exec(line, ns)
            except Exception:
                pass
    exec(compile(seg, '_r790_sets', 'exec'), ns)
    return ns['SETS'], ns['C']


def collect(name, cfg, C):
    root = os.path.join(C, cfg['root'])
    rels = []
    if 'files' in cfg:
        rels += list(cfg['files'])
    if 'glob' in cfg and os.path.isdir(root):
        rels += sorted(f for f in os.listdir(root) if f.endswith('.c') and os.path.isfile(os.path.join(root, f)))
    for sub in cfg.get('multi', []):
        dd = os.path.join(root, sub)
        if os.path.isdir(dd):
            rels += sorted(os.path.join(sub, f) for f in os.listdir(dd) if f.endswith('.c'))
    skip = set(cfg.get('skip', []))
    out = []
    seen = set()
    for rel in rels:
        rel = rel.replace('\\', '/').lstrip('./')
        base = os.path.basename(rel)
        p = os.path.join(root, rel)
        if base in skip or not os.path.isfile(p):
            continue
        k = os.path.normcase(os.path.abspath(p))
        if k in seen:
            continue
        seen.add(k)
        out.append((rel, p))
    return out


def clean_env():
    env = dict(os.environ)
    for k in list(env):
        if k in ('QCC_MEM_REPORT', 'QCC_DUMP', 'QCC_TEST_BIN') or k.startswith('QCC_DBG'):
            env.pop(k, None)
    env[_QCGEN] = 'legacy'
    env['QCC_RT_PATH'] = os.path.join(ROOT, 'srclib', 'qcc_rt.c')
    return env


def compile_c(cc, src, out, flags, ir, env0):
    env = dict(env0)
    if ir:
        env[_QCGEN] = 'ir'
    else:
        env[_QCGEN] = 'legacy'
    try:
        r = subprocess.run([cc, src, '-c', '-o', out] + flags, capture_output=True, timeout=300, env=env, cwd=ROOT)
    except subprocess.TimeoutExpired:
        return None, 'TIMEOUT'
    if r.returncode != 0:
        msg = (r.stdout or b'') + (r.stderr or b'')
        line = next((l for l in msg.decode('utf-8', 'replace').splitlines() if 'ERR' in l), '')
        return None, 'rc=%d %s' % (r.returncode, line[:100])
    return hashlib.sha256(open(out, 'rb').read()).hexdigest(), ''


def classify(o):
    if any(o[k] is None for k in ('o0l', 'o0i', 'opl', 'opi')):
        return 'FAIL'
    s = o['o0l'] == o['o0i']
    st = o['opl'] == o['opi']
    if s and st and o['o0l'] == o['opl']:
        return 'ALL_SAME'
    if s and st:
        return 'CROSS_TIER_DIFF'
    if (not s) and (not st):
        return 'BOTH_TIER_DIFF'      # 类A: 与优化档无关
    if not s:
        return 'O0_ONLY_DIFF'        # 类B: 仅 -O0 档
    return 'OPT_ONLY_DIFF'           # 类B: 仅 -Opt 档


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default='qcc_zh_seed.exe')
    ap.add_argument('--opt-cc', default='')
    ap.add_argument('--json', default='')
    ap.add_argument('--jobs', type=int, default=2)
    ap.add_argument('--all-2way', action='store_true', help='13 套全量语料两档 legacy 自差 (O0-L vs Opt-L)')
    ap.add_argument('--work', default='')
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(ROOT, a.cc)
    optcc = a.opt_cc if os.path.isabs(a.opt_cc) else os.path.join(ROOT, a.opt_cc) if a.opt_cc else ''
    for x in (cc, optcc):
        if not x or not os.path.exists(x):
            print('[环境] 缺编译器: %r' % x); return 2
    try:
        SETS, C = load_sets()
    except Exception as e:
        print('[环境] 载入 SETS 失败: %r' % (e,)); return 2
    wd = a.work or tempfile.mkdtemp(prefix='qcc_selfdiff_')
    os.makedirs(wd, exist_ok=True)
    env0 = clean_env()

    if not a.all_2way:
        results = []
        for name, rel, oldst in DEFAULT_TARGETS:
            cfg = SETS[name]
            root = os.path.join(C, cfg['root'])
            files = dict(collect(name, cfg, C))
            key = rel.replace('\\', '/')
            src = files.get(key)
            if src is None:
                # 宽松匹配: 相对路径后缀 / basename
                cand = [p for r, p in files.items() if r == key or r.endswith('/' + key) or os.path.basename(r) == os.path.basename(key)]
                src = cand[0] if len(cand) == 1 else None
            if src is None:
                print('%-8s %-32s MISSING-CORPUS' % (name, rel)); results.append({'set': name, 'rel': rel, 'old': oldst, 'class': 'MISSING'}); continue
            flags = [x.replace('{root}', root) for x in cfg.get('flags', [])]
            tag = name + '_' + key.replace('/', '__')[:-2]
            outs = {'o0l': os.path.join(wd, tag + '.o0l.o'), 'o0i': os.path.join(wd, tag + '.o0i.o'),
                    'opl': os.path.join(wd, tag + '.opl.o'), 'opi': os.path.join(wd, tag + '.opi.o')}
            rec = {'set': name, 'rel': rel, 'old': oldst, 'src': src}
            for k, (exe, ir) in {'o0l': (cc, False), 'o0i': (cc, True), 'opl': (optcc, False), 'opi': (optcc, True)}.items():
                h, err = compile_c(exe, src, outs[k], flags, ir, env0)
                rec[k] = h
                if h is None:
                    rec['err_' + k] = err
            rec['class'] = classify(rec)
            results.append(rec)
            print('%-8s %-32s [%-16s -> %-16s] %s %s' % (name, rel, oldst, rec['class'],
                  ' '.join('%s=%s' % (k, (rec[k] or 'FAIL')[:8]) for k in ('o0l', 'o0i', 'opl', 'opi')),
                  ' | '.join('%s:%s' % (k[4:], rec['err_' + k]) for k in ('o0l', 'o0i', 'opl', 'opi') if 'err_' + k in rec)), flush=True)
        from collections import Counter
        cnt = Counter(r['class'] for r in results)
        print('=' * 70)
        print('自差归类 (12-23 异常名单 %d 条): %s' % (len(results), dict(cnt)))
        print('类A (BOTH_TIER_DIFF 与优化档无关): %s' % ', '.join(r['set'] + '/' + r['rel'] for r in results if r['class'] == 'BOTH_TIER_DIFF'))
        print('类B (档敏感 O0_ONLY/OPT_ONLY): %s' % ', '.join(r['set'] + '/' + r['rel'] for r in results if r['class'] in ('O0_ONLY_DIFF', 'OPT_ONLY_DIFF')))
        if a.json:
            open(a.json, 'w', encoding='utf-8').write(json.dumps({'cc': cc, 'opt_cc': optcc, 'results': results}, ensure_ascii=False, indent=1))
        return 0

    # 全量两档 legacy 自差 (O0-L vs Opt-L)
    tasks = []
    for name, cfg in SETS.items():
        for rel, p in collect(name, cfg, C):
            tasks.append((name, rel, p, [x.replace('{root}', os.path.join(C, cfg['root'])) for x in cfg.get('flags', [])]))

    def one2(t):
        name, rel, src, flags = t
        tag = name + '_' + rel.replace('/', '__')[:-2]
        a1 = os.path.join(wd, tag + '.o0l.o'); b1 = os.path.join(wd, tag + '.opl.o')
        h1, e1 = compile_c(cc, src, a1, flags, False, env0)
        h2, e2 = compile_c(optcc, src, b1, flags, False, env0)
        if h1 is None or h2 is None:
            return {'set': name, 'rel': rel, 'class': 'FAIL', 'err': e1 or e2}
        return {'set': name, 'rel': rel, 'class': 'SAME' if h1 == h2 else 'CROSS_TIER_DIFF'}

    t0 = time.time()
    with ThreadPoolExecutor(max_workers=max(1, a.jobs)) as ex:
        res2 = list(ex.map(one2, tasks))
    from collections import Counter
    cnt = Counter(r['class'] for r in res2)
    print('全量两档 legacy 自差 (O0-L vs Opt-L): total=%d %s  (%.0fs, jobs=%d)' % (len(res2), dict(cnt), time.time() - t0, a.jobs))
    for r in res2:
        if r['class'] != 'SAME':
            print('  %-10s %-10s %-36s %s' % (r['class'], r['set'], r['rel'], r.get('err', '')))
    if a.json:
        open(a.json, 'w', encoding='utf-8').write(json.dumps({'cc': cc, 'opt_cc': optcc, 'mode': 'all-2way',
                                                              'counts': dict(cnt), 'results': res2}, ensure_ascii=False, indent=1))
    return 0


if __name__ == '__main__':
    sys.exit(main())
