# -*- coding: utf-8 -*-
"""check_err_anchor_coverage —— D2 错误码锚覆盖闸 (2026-12-19).

1) 统计 `srclib_jiayan/qcc_zh.jy` 全部 `发错误("A####")` 源码错误码，
   扫描 tests/ scripts/ tools/ 递归 + 根 *.c/*.h 的 `// @EXPECTED err:` 锚；
   断言每个源码错误码 >=3 个锚文件（D2 目标：零锚=0，1-2 锚=0）。
2) 真跑 `tools/err_anchors/err_*.c` 新增锚：用 --cc 编译器逐个编译，
   断言 rc!=0 且输出含该文件首行声明的错误码。
用法: python scripts/check_err_anchor_coverage.py [--cc <exe>] [--no-run]
"""
from qcc_codegen import ENV_VAR as _QCGEN
import argparse
import collections
import hashlib
import io
import os
import re
import subprocess
import sys

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
QJ = ROOT
SRC = os.path.join(ROOT, 'srclib_jiayan', 'qcc_zh.jy')
NEW_DIR = os.path.join(ROOT, 'tools', 'err_anchors')

def collect():
    src = io.open(SRC, encoding='utf-8').read()
    codes = set(re.findall(r'发错误\s*\(\s*"([A-Z]\d{4})"', src))
    anch = collections.defaultdict(set)
    files = []
    for base in ('tests', 'scripts', 'tools'):
        r = os.path.join(ROOT, base)
        for dp, dn, fn in os.walk(r):
            if '__pycache__' in dp:
                continue
            for f in fn:
                if not f.endswith(('.c', '.h', '.py', '.ps1')):
                    continue
                p = os.path.join(dp, f)
                files.append(p)
    for f in os.listdir(ROOT):
        p = os.path.join(ROOT, f)
        if os.path.isfile(p) and f.endswith(('.c', '.h')):
            files.append(p)
    for p in files:
        try:
            txt = io.open(p, encoding='utf-8-sig', errors='replace').read()
        except Exception:
            continue
        for line in txt.splitlines():
            m = re.search(r'//\s*@EXPECTED\s+err:(.+)$', line)
            if m:
                for c in re.findall(r'\b[A-Z]\d{4}\b', m.group(1)):
                    if c in codes:
                        anch[c].add(os.path.relpath(p, ROOT).replace('\\', '/'))
    return codes, anch

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.environ.get('QCC_TEST_BIN') or os.path.join(ROOT, 'qcc_zh_v2.exe'))
    ap.add_argument('--no-run', action='store_true')
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(ROOT, a.cc)
    codes, anch = collect()
    print('源码错误码: %d' % len(codes))
    zero = sorted(c for c in codes if len(anch[c]) == 0)
    one2 = sorted(c for c in codes if 1 <= len(anch[c]) <= 2)
    print('零锚: %d %s' % (len(zero), ' '.join(zero)))
    print('1-2 锚: %d %s' % (len(one2), ' '.join(one2[:20]) + (' ...' if len(one2) > 20 else '')))
    ok = (len(zero) == 0 and len(one2) == 0)
    if not ok:
        print('[FAIL] D2 覆盖未达标')
    # 新增锚正文唯一性硬闸: 不允许复制既有锚凑数 —— 归一化后再比（去注释/去 @EXPECTED/去 filler 函数/
    # 去 `_kN` 数字后缀/去数字/压空白）。只看原文哈希会被注释和填充函数轻易绕过（2026-12-19 skeptic 打回）。
    def _norm_anchor_body(rawb):
        txt = rawb.decode('utf-8', 'surrogateescape')
        split = re.compile(r'("(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|//[^\n]*|/\*.*?\*/)', re.S)
        parts = split.split(txt)
        out = []
        for k, p in enumerate(parts):
            if k % 2 == 1 and (p.startswith('//') or p.startswith('/*')):
                out.append(' ')
            else:
                out.append(p)
        txt = ''.join(out)
        lines = []
        for l in txt.splitlines():
            st = l.strip()
            if st.startswith('@EXPECTED'):
                continue
            if '净垫' in l or re.search(r'\bpad_\d+', l):
                continue
            lines.append(l)
        txt = '\n'.join(lines)
        txt = re.sub(r'_+[A-Za-z]*\d+', '', txt)
        txt = re.sub(r'\d+', '', txt)
        return re.sub(r'\s+', ' ', txt).strip()

    seen_hash = {}
    dup_bad = []
    new_files_all = sorted(f for f in os.listdir(NEW_DIR) if f.startswith('err_') and f.endswith('.c'))
    for f in new_files_all:
        p = os.path.join(NEW_DIR, f)
        rawb = io.open(p, 'rb').read()
        norm = _norm_anchor_body(rawb)
        h = hashlib.sha256(norm.encode('utf-8', 'surrogateescape')).hexdigest()
        if h in seen_hash:
            dup_bad.append((f, 'duplicate normalized body of ' + seen_hash[h]))
        elif not norm:
            dup_bad.append((f, 'empty normalized body'))
        else:
            seen_hash[h] = f
        if b'witness copied' in rawb:
            dup_bad.append((f, 'witness copied note'))
        if '净垫' in rawb.decode('utf-8', 'replace') or re.search(r'\bpad_\d+', rawb.decode('utf-8', 'replace')):
            dup_bad.append((f, 'unused filler fn present'))
    print('新增锚唯一性(归一化): %d 个, 唯一 %d, 违规 %d' % (len(new_files_all), len(seen_hash), len(dup_bad)))
    for b in dup_bad[:20]:
        print('  DUP', b)
    if dup_bad:
        print('[FAIL] 新增错误码锚存在重复正文/复制占位')
        ok = False
    # run new anchors
    if not a.no_run:
        if not os.path.exists(cc):
            print('[FAIL] 编译器不存在: %s' % cc)
            return 2
        env = dict(os.environ)
        env['QCC_RT_PATH'] = os.path.join(ROOT, 'srclib', 'qcc_rt.c')
        env['PYTHONIOENCODING'] = 'utf-8'
        for k in list(env):
            if k.startswith('QCC_DBG') or k in ('QCC_DUMP', _QCGEN):
                env.pop(k)
        bad = []
        files = sorted(f for f in os.listdir(NEW_DIR) if f.startswith('err_') and f.endswith('.c'))
        for f in files:
            p = os.path.join(NEW_DIR, f)
            head = io.open(p, encoding='utf-8-sig', errors='replace').read(400)
            m = re.search(r'@EXPECTED\s+err:\s*([A-Z]\d{4})', head)
            if not m:
                bad.append((f, 'no @EXPECTED err'))
                continue
            want = m.group(1)
            r = subprocess.run([cc, p, '-o', p + '.tmp.exe'], capture_output=True, env=env, cwd=ROOT, timeout=120)
            msg = ((r.stdout or b'') + (r.stderr or b'')).decode('utf-8', 'replace')
            if r.returncode == 0 or want not in msg:
                bad.append((f, want, 'rc=%d' % r.returncode, msg.splitlines()[-1][:120] if msg.splitlines() else ''))
        print('新增锚真跑: %d 个, 失败 %d' % (len(files), len(bad)))
        for b in bad[:20]:
            print('  BAD', b)
        if bad:
            print('[FAIL] 新增错误码锚真跑失败')
            ok = False
    print('=== D2 错误码锚覆盖: %s ===' % ('PASS' if ok else 'FAIL'))
    return 0 if ok else 1

if __name__ == '__main__':
    sys.exit(main())
