#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""holdout_audit —— G1.6 holdout 四件套之「污染审计 / 引用审计」（2026-12-20）。

做三件事（fail-closed）：
  1. 引用审计（13 套公开语料）：对每一套统计源文件数、被仓库 `git ls-files` 文本提及的
     文件名词元数、以及 set 名被多少跟踪文件提到 ⟹ 输出 `contaminated=YES/NO`，证明
     13 套已被逐文件引用、不能当 holdout（路线 v3 Gate 3.3：明文登记、永不作 holdout）。
  2. holdout 清单审计（`holdout/holdout_manifest.json`）：
     - 必须有 来源 / 存放 / 换批 / 污染审计 四段；
     - 候选 holdout 不得与 13 套公开语料重名/同根；
     - 存放根（storage_root）不得位于本仓库内（holdout 不进 AI 可读路径）；
     - 仓库内不得出现 holdout 源码（`holdout/` 下只允许 manifest/README 等元数据）。
  3. `--write` 把引用审计表写入 `manual/HOLDOUT污染审计.md`；默认只打印摘要。

用法:
  python -X utf8 scripts/holdout_audit.py [--corpus-root D:\\qiyuan_home\\corpus] [--write]
退出码: 0 = 审计通过（13 套均判 contaminated 且清单合规；语料根缺失时只审清单并注明 SKIP 文件计数） / 1 = 违规
"""
import argparse
import io
import json
import os
import re
import subprocess
import sys

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MANIFEST = os.path.join(REPO, 'holdout', 'holdout_manifest.json')
REPORT = os.path.join(REPO, 'manual', 'HOLDOUT污染审计.md')
GIT_DIR = r'C:\Users\Administrator\Desktop\git-2.45.2'

# 13 套公开语料（逐字对齐 scripts/_r790_scan.py SETS 的 root；git 不在 corpus 根下）
PUBLIC = [
    ('lua', 'lua-5.4.7', ['lua', 'lua-5.4.7']),
    ('zlib', 'zlib-1.3.1', ['zlib']),
    ('libpng', 'libpng-1.6.43', ['libpng']),
    ('libjpeg', 'libjpeg-turbo-3.0.3', ['libjpeg']),
    ('redis', r'redis-7.2.5\src', ['redis']),
    ('curl', r'curl-curl-8_9_1\lib', ['curl']),
    ('sqlite', r'sqlite-amalgamation-3530400\sqlite-amalgamation-3530400', ['sqlite']),
    ('tcc', 'tinycc-release_0_9_27', ['tinycc', 'tcc']),
    ('cpython', 'cpython-3.12.5', ['cpython']),
    ('ffmpeg', 'FFmpeg-n6.1.1', ['ffmpeg']),
    ('openssl', 'openssl-openssl-3.3.1', ['openssl']),
    ('git', GIT_DIR, ['git-2.45.2']),
    ('pg', 'postgres-REL_16_4', ['postgres']),
]

TOKEN_RE = re.compile(r'[A-Za-z0-9_][A-Za-z0-9_.\-]*\.(?:c|h)')


def tracked_files():
    r = subprocess.run(['git', 'ls-files'], cwd=REPO, capture_output=True, text=True, encoding='utf-8', errors='replace')
    return [x.strip() for x in (r.stdout or '').splitlines() if x.strip()]


def repoTokens():
    toks = set()
    texts = []
    for rel in tracked_files():
        p = os.path.join(REPO, rel)
        try:
            if os.path.getsize(p) > 4_000_000:
                continue
            t = io.open(p, encoding='utf-8-sig', errors='replace').read()
        except Exception:
            continue
        texts.append((rel, t.lower()))
        toks.update(TOKEN_RE.findall(t))
    return toks, texts


def audit_public(corpus_root, toks, texts):
    rows = []
    for name, relroot, aliases in PUBLIC:
        root = relroot if os.path.isabs(relroot) else os.path.join(corpus_root, relroot)
        exists = os.path.isdir(root)
        c_files = []
        if exists:
            for r, ds, fs in os.walk(root):
                for f in fs:
                    if f.endswith('.c'):
                        c_files.append(f)
        cited_tokens = 0
        for f in set(c_files):
            if f in toks:
                cited_tokens += 1
        mention_files = 0
        for _rel, tl in texts:
            if any(a.lower() in tl for a in aliases):
                mention_files += 1
        contaminated = (cited_tokens > 0) or (mention_files > 0)
        rows.append({
            'set': name, 'root': root, 'exists': exists, 'c_files': len(c_files),
            'cited_c_basenames': cited_tokens, 'mention_files': mention_files,
            'contaminated': bool(contaminated),
        })
    return rows


def audit_manifest(rows):
    bad = []
    d = None
    if not os.path.exists(MANIFEST):
        return ['缺 holdout/holdout_manifest.json'], None
    try:
        d = json.load(io.open(MANIFEST, encoding='utf-8'))
    except Exception as e:
        return ['manifest 读不出: %r' % (e,)], None
    for key in ('policy', 'sources', 'storage', 'rotation', 'contamination_audit'):
        if key not in d:
            bad.append('manifest 缺段: %s' % key)
    pubnames = set(x[0] for x in PUBLIC)
    for c in d.get('sources', {}).get('candidates', []):
        nm = (c.get('name') or '').lower()
        if nm in pubnames:
            bad.append('候选 holdout 与公开语料重名: %s' % nm)
    st = d.get('storage', {})
    sroot = st.get('storage_root') or ''
    if not sroot:
        bad.append('storage_root 为空')
    else:
        try:
            rp = os.path.abspath(REPO)
            ap = os.path.abspath(sroot)
            if ap == rp or ap.startswith(rp + os.sep):
                bad.append('storage_root 位于仓库内（违反 holdout 不进 AI 可读路径）: %s' % sroot)
        except Exception:
            pass
    if st.get('in_repo') is not False:
        bad.append('storage.in_repo 必须为 false')
    rot = d.get('rotation', {})
    for k in ('max_uses_per_set', 'burned', 'reserve_min'):
        if k not in rot:
            bad.append('rotation 缺字段: %s' % k)
    if len(rot.get('burned', [])) < 13:
        bad.append('rotation.burned 应至少登记 13 套公开语料（永不作 holdout）')
    # holdout 目录下只允许元数据（不得出现 holdout 源码）
    hd = os.path.join(REPO, 'holdout')
    if os.path.isdir(hd):
        allowed = {'.json', '.md', '.txt', '.yml', '.yaml'}
        for r, ds, fs in os.walk(hd):
            for f in fs:
                if os.path.splitext(f)[1].lower() not in allowed:
                    bad.append('holdout/ 下出现非元数据文件（holdout 源码不得入仓）: %s' % os.path.join(r, f))
    # 引用审计结论：13 套必须全部 contaminated（有文件计数时）
    for row in rows:
        if row['exists'] and not row['contaminated']:
            bad.append('公开语料 %s 未判 contaminated（引用审计异常）' % row['set'])
        if (not row['exists']) and (row['mention_files'] == 0):
            bad.append('公开语料 %s 既无本地目录又无仓库提及（无法证明污染）' % row['set'])
    return bad, d


def write_report(rows, bad, manifest_ok):
    L = ['# HOLDOUT 污染审计（G1.6 · 生成自 `scripts/holdout_audit.py`）', '',
         '> 口径：对 13 套公开语料做引用审计 —— 只要其 .c 文件名/套名出现在仓库跟踪文件中，即判 **contaminated**，永不作为 holdout。',
         '> 复跑：`python -X utf8 scripts/holdout_audit.py --write`', '',
         '| 公开语料 | 根目录 | .c 文件数 | 被仓库提及的 .c 文件名词元 | 提及套名的跟踪文件数 | contaminated |',
         '|:--|:--|--:|--:|--:|:--|']
    for r in rows:
        L.append('| %s | `%s` | %s | %s | %d | **%s** |' % (
            r['set'], r['root'], r['c_files'] if r['exists'] else 'SKIP(目录缺失)',
            r['cited_c_basenames'] if r['exists'] else '—', r['mention_files'],
            'YES' if r['contaminated'] else 'NO'))
    L += ['', '## 清单合规（holdout 四件套）', '',
          '- `holdout/holdout_manifest.json`：来源 / 存放 / 换批 / 污染审计四段 — %s' % ('PASS' if manifest_ok else 'FAIL'),
          '- holdout 源码不入仓 / storage_root 在仓库外（非 AI 可读路径）/ 候选不与 13 套重名 — %s' % ('PASS' if not bad else 'FAIL')]
    if bad:
        for b in bad:
            L.append('- ❌ ' + b)
    io.open(REPORT, 'w', encoding='utf-8', newline='\n').write('\n'.join(L) + '\n')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--corpus-root', default=r'D:\qiyuan_home\corpus')
    ap.add_argument('--write', action='store_true')
    a = ap.parse_args()
    toks, texts = repoTokens()
    rows = audit_public(a.corpus_root, toks, texts)
    bad, _d = audit_manifest(rows)
    if a.write:
        write_report(rows, bad, not bad)
    print('holdout 污染审计（13 套公开语料）：')
    for r in rows:
        print('  %-8s exists=%-5s c_files=%-5s cited=%-5s mention_files=%-5s contaminated=%s'
              % (r['set'], r['exists'], r['c_files'], r['cited_c_basenames'], r['mention_files'], r['contaminated']))
    if bad:
        print('[FAIL] holdout 清单/引用审计：')
        for b in bad:
            print('   -', b)
        return 1
    print('HOLDOUT_AUDIT PASS: 13 套均判 contaminated（永不作 holdout）· 清单四件套合规 · 源码不入仓 · storage_root 在仓库外')
    return 0


if __name__ == '__main__':
    sys.exit(main())
