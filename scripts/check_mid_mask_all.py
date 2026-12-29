#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""check_mid_mask_all —— 0-F 扩掩码正式包判据（2026-12-29 虾米 · 施工表 0-E）。

口径（蓝图 C3 + 施工表 0-E）：
  * `32767` 保留 = 15 位 全禁 哨兵（位 0..14）。它 必须 有 **具名 常量** `#define 中端掩全 32767`，
    源码里 中端禁表 不得再出现 `32767` 字面量（字面量散落 = 明天 新增位 时 漏改/改错 的根源）。
  * 7 处 同步清单（新位只改 位表 + 中端位数，其余 6 处 必须 同现；判据 由 本脚本 + check_mid_bit_registry 守）：
      ① 位表/位数（中端位表 / 中端位数）
      ② 中端有开（位循环自动：中端位表[0..中端位数)）
      ③ 中端pass调度：`中端允(bit)` 且 该 分支 ++ 中端pass数/中端跑数
      ④ CLI：`--no-mid-<code>` 且 `中端禁表 = 中端禁表 | <bit>`
      ⑤ env：`QCC_MID_OFF` 的 `查找子串(关列, "<code>")` 且 `| <bit>`
      ⑥ help：`--no-mid-<dce|cse|...|all>` 列表 token 含 code
      ⑦ 判据 登记：check_mid_bit_registry.REGISTRY（由 该 脚本 独立 守；本脚本 只 校验 ①..⑥ + 掩码 自身）
  * 动态 断言（真跑 编译器 真路径）：
      `cc -O2 --no-mid-all -c 探针`（QCC_IR_STATS=1）⟹ stderr 出现
      `[IR-STATS] mid opt=2 off=32767 passes=0 run=0 …` 且 rc=0，且 产物 sha == `cc -O1 -c` 产物 sha
      （= `--no-mid-all == -O1` 红线，且 passes==0 && 禁表==32767 可机判）。
  * `--self-test`（破坏性）：
      篡改 源 文本（去掉 #define / 塞回 `中端禁表 = 32767;` / 删一处 CLI 位 / 删 help token）后 静态断言 必红。

用法（甲言仓库根）:
  python -X utf8 scripts/check_mid_mask_all.py [--cc qcc_zh_seed.exe] [--src <主源>]
  python -X utf8 scripts/check_mid_mask_all.py --self-test
退出码: 0 = PASS / 1 = RED / 2 = 环境缺
"""
import argparse
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_SRC = os.path.join(REPO, 'srclib_jiayan', 'qcc_zh.jy')
RT = os.path.join(REPO, 'srclib', 'qcc_rt.c')
MASK = 32767

PROBE = r'''#include <stdio.h>
struct S { int a; int b; };
int f(struct S *p, int n) {
    int i, s = 0;
    for (i = 0; i < n; i++) { s += p->a + p->a; }
    return s;
}
int main(void) { struct S s = {3, 4}; printf("%d\n", f(&s, 10)); return 0; }
'''

# code -> (bit, 中文名 复位/统计名 不强制；只 用于 诊断)
BITS = [
    (1, 'dce'), (2, 'cse'), (4, 'gvn'), (8, 'licm'), (16, 'rot'), (32, 'promo'),
    (64, 'magic'), (128, 'unroll'), (256, 'inline'), (512, 'cmov'),
    (1024, 'argpass'), (2048, 'devirt'), (4096, 'aa'), (8192, 'loop'), (16384, 'ra'),
]


def static_checks(lines):
    """返回 (bad, info)。lines: 源 行 list。"""
    bad = []
    info = []
    src = '\n'.join(lines)

    # S1 具名掩码常量
    n_def = len(re.findall(r'(?m)^#define\s+中端掩全\s+32767\b', src))
    n_lit = len(re.findall(r'中端禁表\s*=\s*32767\b', src))
    n_named = len(re.findall(r'中端禁表\s*=\s*中端掩全\b', src))
    info.append('S1 #define 中端掩全 32767 x%d ; 中端禁表=32767 字面 x%d ; 中端禁表=中端掩全 x%d' % (n_def, n_lit, n_named))
    if n_def != 1:
        bad.append('S1 具名 常量 #define 中端掩全 32767 应 恰 1 处, 实 %d' % n_def)
    if n_lit != 0:
        bad.append('S1 源码 仍 有 中端禁表 = 32767 字面量 %d 处 (应 用 中端掩全)' % n_lit)
    if n_named < 2:
        bad.append('S1 中端禁表 = 中端掩全 应 >=2 (env all + CLI --no-mid-all), 实 %d' % n_named)

    # S2 32767 字面量 白名单（其余 行 出现 -> 红）
    allowed = [r'#define\s+中端掩全\s+32767\b', r'RAND_MAX', r'SHRT_MAX', r'INT16_MAX', r'中端掩全']
    for i, L in enumerate(lines, 1):
        if '32767' not in L:
            continue
        if any(re.search(p, L) for p in allowed):
            continue
        bad.append('S2 行 %d 出现 32767 字面量 而 非 白名单: %s' % (i, L.strip()[:120]))

    # S3 位表 vs 清单 + 掩码覆盖
    tb = None
    for L in lines:
        if '中端位表[' in L and '=' in L and '{' in L:
            mm = re.search(r'\{([^}]*)\}', L)
            if mm:
                tb = [int(x.strip()) for x in mm.group(1).split(',') if x.strip().isdigit()]
            break
    if not tb:
        bad.append('S3 找不到 中端位表 定义')
    else:
        want = [b for b, _ in BITS]
        if sorted(tb) != sorted(want):
            bad.append('S3 中端位表 %s != 清单 %s' % (tb, want))
        for b in tb:
            if (MASK & b) == 0:
                bad.append('S3 位 %d 不在 中端掩全 %d 内' % (b, MASK))
        info.append('S3 中端位表 %d 位, 全在 中端掩全 %d 内' % (len(tb), MASK))

    # 找 调度 body
    diao = []
    for i, L in enumerate(lines):
        if re.search(r'中端pass调度\s*\(\s*空\s*\)', L):
            for j in range(i, min(i + 120, len(lines))):
                diao.append(lines[j])
                if j > i and lines[j].strip() == '}':
                    break
            break
    if not diao:
        bad.append('S3 找不到 中端pass调度() 函数体')
    diao_txt = '\n'.join(diao)

    # 找 help 行 tokens
    help_codes = set()
    for L in lines:
        if '--no-mid-<' in L and '|' in L:
            mm = re.search(r'--no-mid-<([^>]*)>', L)
            if mm and len(mm.group(1).split('|')) > 3:
                help_codes = set(x.strip() for x in mm.group(1).split('|') if x.strip())
                break
    if not help_codes:
        bad.append('S4 找不到 help 的 --no-mid-<...> 行')

    # S4 每位 6 处
    for b, code in BITS:
        miss = []
        if tb and b not in tb:
            miss.append('位表')
        if not re.search(r'中端允\(%d\)' % b, diao_txt):
            miss.append('调度 中端允(%d)' % b)
        else:
            # 调度 该 分支 内 必须 ++ 中端pass数/中端跑数
            pat = re.search(r'中端允\(%d\)\)\s*\{[^}]*中端pass数\+\+[^}]*中端跑数\+\+' % b, diao_txt)
            if not pat:
                miss.append('调度(%d) 分支 未 ++passes/run' % b)
        # CLI 行
        cli_ok = False
        for L in lines:
            if ('--no-mid-%s"' % code) in L and re.search(r'中端禁表\s*=\s*中端禁表\s*\|\s*%d\b' % b, L):
                cli_ok = True
                break
        if not cli_ok:
            miss.append('CLI --no-mid-%s | %d' % (code, b))
        # env 行
        env_ok = False
        for L in lines:
            if ('查找子串(关列, "%s")' % code) in L and re.search(r'中端禁表\s*=\s*中端禁表\s*\|\s*%d\b' % b, L):
                env_ok = True
                break
        if not env_ok:
            miss.append('env QCC_MID_OFF "%s" | %d' % (code, b))
        # help token
        if code not in help_codes:
            miss.append('help token %s' % code)
        if miss:
            bad.append('S4 同步 缺 (bit %d %s): %s' % (b, code, ' / '.join(miss)))

    if not any('S3 中端位表 %s' in x for x in bad) and tb:
        info.append('S4 7 处 同步: 每位 位表/调度/CLI/env/help 齐 (⑥ ⑦ 由 bitreg 守)')
    return bad, info


def dyn_check(cc, lines, work, static_ok, src_path):
    """动态: --no-mid-all == -O1 且 passes==0 && off==32767。"""
    bad = []
    info = []
    probe = os.path.join(work, 'probe.c')
    open(probe, 'w', encoding='utf-8', newline='\n').write(PROBE)
    env = dict(os.environ)
    env['QCC_RT_PATH'] = RT
    for k in list(env):
        if k.startswith('QCC_DBG') or k in ('QCC_CODEGEN', 'QCC_DUMP', 'QCC_MID_OFF', 'QCC_IR_STATS'):
            env.pop(k, None)
    o1 = os.path.join(work, 'o1.o')
    oa = os.path.join(work, 'all.o')
    r1 = subprocess.run([cc, '-O1', '-c', probe, '-o', o1], cwd=REPO, env=env, capture_output=True, timeout=300)
    env2 = dict(env)
    env2['QCC_IR_STATS'] = '1'
    ra = subprocess.run([cc, '-O2', '--no-mid-all', '-c', probe, '-o', oa], cwd=REPO, env=env2, capture_output=True, timeout=300)
    if r1.returncode != 0:
        bad.append('S5 -O1 -c rc=%d' % r1.returncode)
    if ra.returncode != 0:
        bad.append('S5 -O2 --no-mid-all -c rc=%d' % ra.returncode)
    st = ((ra.stderr or b'') + (ra.stdout or b'')).decode('utf-8', 'replace')
    m = None
    for L in st.splitlines():
        if '[IR-STATS] mid ' in L:
            m = L
            break
    if not m:
        bad.append('S5 --no-mid-all 未 打出 [IR-STATS] mid (QCC_IR_STATS=1)')
    else:
        info.append('S5 stats: ' + m.strip()[:160])
        mo = re.search(r'opt=(\d+)\s+off=(\d+)\s+passes=(\d+)\s+run=(\d+)', m)
        if not mo:
            bad.append('S5 stats 行 无 opt/off/passes/run 字段')
        else:
            opt, off, passes, run = int(mo.group(1)), int(mo.group(2)), int(mo.group(3)), int(mo.group(4))
            if opt != 2:
                bad.append('S5 opt=%d != 2' % opt)
            if off != MASK:
                bad.append('S5 --no-mid-all off=%d != %d (禁表!=中端掩全)' % (off, MASK))
            if passes != 0 or run != 0:
                bad.append('S5 --no-mid-all passes=%d run=%d != 0 (应 全 关)' % (passes, run))
    if r1.returncode == 0 and ra.returncode == 0 and os.path.exists(o1) and os.path.exists(oa):
        h1 = hashlib.sha256(open(o1, 'rb').read()).hexdigest()
        ha = hashlib.sha256(open(oa, 'rb').read()).hexdigest()
        if h1 != ha:
            bad.append('S5 -O2 --no-mid-all 产物 != -O1 产物 (sha %s.. vs %s..)' % (h1[:12], ha[:12]))
        else:
            info.append('S5 -O2 --no-mid-all .o == -O1 .o (sha %s..)' % h1[:12])
    return bad, info


def self_test(lines):
    """破坏性 自检: 4 种 篡改 必红 (静态 部分)。返回 (ok, msgs)。"""
    msgs = []
    cases = []
    # 1 去掉 具名 常量
    t1 = [L for L in lines if not L.startswith('#define 中端掩全')]
    cases.append(('去 #define 中端掩全', t1))
    # 2 塞回 字面量
    t2 = list(lines)
    for i, L in enumerate(t2):
        if '中端禁表 = 中端掩全' in L:
            t2[i] = L.replace('中端禁表 = 中端掩全', '中端禁表 = 32767', 1)
            break
    cases.append(('塞回 32767 字面量', t2))
    # 3 删 一 条 CLI 位
    t3 = list(lines)
    for i, L in enumerate(t3):
        if '--no-mid-devirt"' in L and '| 2048' in L:
            t3[i] = '/* removed */'
            break
    cases.append(('删 --no-mid-devirt', t3))
    # 4 删 help token
    t4 = list(lines)
    for i, L in enumerate(t4):
        if '--no-mid-<' in L and '|' in L and '|devirt' in L:
            t4[i] = L.replace('|devirt', '')
            break
    cases.append(('删 help token devirt', t4))
    ok = True
    for name, ls in cases:
        bad, _ = static_checks(ls)
        if not bad:
            ok = False
            msgs.append('SELF-TEST 漏检: %s 仍 绿' % name)
        else:
            msgs.append('SELF-TEST 红 对: %s -> %s' % (name, bad[0][:80]))
    return ok, msgs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(REPO, 'qcc_zh_seed.exe'))
    ap.add_argument('--src', default=DEFAULT_SRC)
    ap.add_argument('--self-test', action='store_true')
    a = ap.parse_args()
    src = a.src if os.path.isabs(a.src) else os.path.join(REPO, a.src)
    if not os.path.exists(src):
        print('[环境] 找不到 主源: %s' % src)
        return 2
    lines = open(src, encoding='utf-8-sig', errors='replace').read().splitlines()

    if a.self_test:
        ok, msgs = self_test(lines)
        for m in msgs:
            print(' ', m)
        print('== 0-F 扩掩码 自检: %s ==' % ('PASS' if ok else 'FAIL'))
        return 0 if ok else 1

    cc = a.cc if os.path.isabs(a.cc) else os.path.join(REPO, a.cc)
    if not os.path.exists(cc):
        print('[环境] 找不到 编译器: %s' % cc)
        return 2
    bad, info = static_checks(lines)
    for x in info:
        print('[info] ' + x)
    work = tempfile.mkdtemp(prefix='qcc_maskall_')
    try:
        if not bad:
            b2, i2 = dyn_check(cc, lines, work, True, src)
            bad += b2
            for x in i2:
                print('[info] ' + x)
        else:
            print('[skip] 静态 已 红, 跳过 动态')
    finally:
        shutil.rmtree(work, ignore_errors=True)
    if bad:
        for b in bad:
            print('[FAIL] ' + b)
        print('== 0-F 扩掩码 判据: FAIL ==')
        return 1
    print('== 0-F 扩掩码 判据: PASS ==')
    return 0


if __name__ == '__main__':
    sys.exit(main())
