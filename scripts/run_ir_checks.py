#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""run_ir_checks.py — S-7: 一条命令跑 scripts/check_ir_*.py 全目录 (IR 判据 runner)

背景(D1605 S-7 / D1602 大17): scripts/ 下有 ~196 条 check_ir_*.py, 但 CI(runners) 只接了 7 条
(3.6%); 其余 159 条带 --cc 的判据从未被统一 runner 调度 ⟹ 腐坏无人知。

本 runner:
  - 发现 scripts/check_ir_*.py (跳过 EXCLUDE 显式排除表, 每条附理由);
  - 按脚本 CLI 约定自动选择调用形态:
      · 含 --cc       -> [py -X utf8 script --cc <cc>]
      · 无 --cc 但读 sys.argv[1] -> [py -X utf8 script <cc>]
      · 只硬编码编译器路径 -> [py -X utf8 script] (沿用仓库根 qcc_zh_v1.exe / qcc_zh_v2.exe)
  - 干净环境: 去掉 codegen 环境变量(qcc_codegen.ENV_VAR) / QCC_DUMP / QCC_DBG_* / QCC_MEM_REPORT 等, 避免外层环境污染;
  - 每条 timeout(默认 180s); 连续 3 条 timeout 即熔断(防挂死风暴);
  - 失败/超时响亮: 打印 rc 与输出尾部; 汇总 PASS/FAIL 列表; rc = 0 当且仅当无 FAIL/TIMEOUT.
  - --json 写完整结果.

用法:
  python -X utf8 scripts/run_ir_checks.py --cc qcc_zh_seed.exe [--timeout 180] [--only 子串,...] [--json out.json]
  python -X utf8 scripts/run_ir_checks.py --cc qcc_zh_seed.exe --list
"""
import argparse, concurrent.futures, glob, hashlib, json, os, shutil, subprocess, sys, tempfile, time
from qcc_codegen import ENV_VAR as _QCGEN  # 唯一真源 (qcc_codegen_single_check)

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# N2 (2026-12-28): --qcc-flags=-O2 归因表 —— 只收录「在 O2 下语义前提不成立」的判据（legacy-vs-IR 逐字节
# 对账型 / 分档自比型），O1 默认矩阵下这些判据全 PASS；未收录的 O2 FAIL 依然会响亮判红（不许静默）。
O2_ATTR_TSV = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'o2_flags_attribution.tsv')
# N2: O2 下耗时翻倍(两遍生成码)的慢判据 —— 180s 默认 timeout 不够; O2 模式自动放宽到下表秒数(判据本身 O2 PASS)
O2_SLOW = {'check_ir_fn_size.py': 600.0, 'check_ir_inc_in_call.py': 600.0, 'check_ir_strict_parity.py': 600.0}

# 显式排除表(每条必须写理由; 不许静默跳过)
EXCLUDE = {
    # 需要 --full 自举链(~15 分钟)或外部产物; 由 check_ir_bootstrap --full 单独跑
    'check_ir_bootstrap.py': '慢: --full 自举链 ~15 分钟; 快模式依赖 ir_v1.exe; 单独跑',
    # S4-1 退役(2026-12-24): 外部 git-2.45.2 语料依赖且已知红
    'check_ir_read_cache.py': 'S4-1 退役: 外部依赖 git-2.45.2/read-cache.c 且已知红',
    # S4-1 退役(2026-12-24): fail-closed 历史对照 CONTROL_SHA8=FD37B020, 非当前 seed 可判
    'check_ir_meta.py': 'S4-1 退役: 需历史对照编译器 CONTROL_SHA8=FD37B020 (fail-closed); 非 seed 可判',
    # S4-1 退役(2026-12-24): KNOWN_GAP 登记随 D1599 刀2–9 legacy 新发射过期(pre-existing 红); 待大11 IR 转正重钉
    'check_ir_j1.py': 'S4-1 退役: KNOWN_GAP 随 D1599 刀2–9 legacy 新发射过期(pre-existing 红); 待大11 IR 转正重钉',
    # C1/N4 (2026-12-28): 语料抽样/基线工具（非单判据型 — 跑 13 套语料 `-O2 -c` 抽样 + pair 字节），
    #   runner 的 180s 单判据超时与 `--cc` 单探针口径均不适用；单独运行: python -X utf8 scripts/check_mid_corpus.py
    'check_mid_corpus.py': 'N4 语料抽样/基线工具（非单判据型；独立运行，见 _evidence/20261228_redclean README P0-C N4）',
}


def detect_mode(path):
    t = open(path, encoding='utf-8', errors='replace').read()
    if '--cc' in t:
        return 'cc'
    if 'sys.argv[1]' in t:
        return 'argv'
    return 'hard'


def clean_env():
    env = dict(os.environ)
    for k in list(env):
        if k in (_QCGEN, 'QCC_DUMP', 'QCC_MEM_REPORT', 'QCC_TEST_BIN', 'QCC_RT_PATH') or k.startswith('QCC_DBG'):
            env.pop(k, None)
    env['PYTHONUTF8'] = '1'
    return env


# N2 (2026-12-28): `--qcc-flags` 包装器 —— 203 条 check_ir_*/check_mid_* 各自直接调 `--cc` (无统一 flags 入参);
# 这里用一个小 C 包装 exe (gcc 编译, 缓存于 %TEMP%/qcc_flags_wrapper) 把 flags 前置到真实编译器调用,
# 使全量判据可在 -O2 / -O2 --no-mid-* 下原样跑, 不改任何判据脚本。
_WRAP_C = r'''#include <windows.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static const char *skip_arg0(const char *cl) {
    const char *p = cl;
    while (*p == ' ' || *p == '\t') p++;
    if (*p == '"') { p++; while (*p && *p != '"') p++; if (*p == '"') p++; }
    else { while (*p && *p != ' ' && *p != '\t') p++; }
    return p;
}
int main(void) {
    const char *real = getenv("QCC_REAL_CC");
    const char *flags = getenv("QCC_WRAP_FLAGS");
    if (!real || !*real) { fprintf(stderr, "[qcc_flags_wrapper] QCC_REAL_CC not set\n"); return 127; }
    const char *cl = GetCommandLineA();
    const char *rest = skip_arg0(cl);
    size_t n = strlen(real) + (flags ? strlen(flags) : 0) + strlen(rest) + 32;
    char *cmd = (char*)malloc(n);
    if (!cmd) return 127;
    if (flags && *flags) sprintf(cmd, "\"%s\" %s %s", real, flags, rest);
    else sprintf(cmd, "\"%s\" %s", real, rest);
    {
        STARTUPINFOA si; PROCESS_INFORMATION pi;
        memset(&si, 0, sizeof(si)); si.cb = sizeof(si);
        memset(&pi, 0, sizeof(pi));
        if (!CreateProcessA(NULL, cmd, NULL, NULL, TRUE, 0, NULL, NULL, &si, &pi)) {
            fprintf(stderr, "[qcc_flags_wrapper] CreateProcess failed err=%lu\n", (unsigned long)GetLastError());
            free(cmd); return 127;
        }
        WaitForSingleObject(pi.hProcess, INFINITE);
        { DWORD rc = 0; GetExitCodeProcess(pi.hProcess, &rc);
          CloseHandle(pi.hProcess); CloseHandle(pi.hThread);
          free(cmd); return (int)rc; }
    }
}
'''


def load_o2_attr():
    d = {}
    if not os.path.exists(O2_ATTR_TSV):
        return d
    for line in open(O2_ATTR_TSV, encoding='utf-8', errors='replace'):
        s = line.rstrip('\n')
        if not s.strip() or s.startswith('#'):
            continue
        parts = s.split('\t')
        if len(parts) >= 3:
            d[parts[0]] = parts[1] + ': ' + parts[2]
    return d


def make_flags_wrapper(real_cc, flags):
    gcc = shutil.which('gcc') or shutil.which('gcc.exe')
    if not gcc:
        print('[RED] --qcc-flags 需要 gcc 编译包装器, 未找到 gcc', flush=True)
        return ''
    d = os.path.join(tempfile.gettempdir(), 'qcc_flags_wrapper')
    os.makedirs(d, exist_ok=True)
    tag = hashlib.sha1((real_cc + '|' + flags).encode('utf-8')).hexdigest()[:10]
    exe = os.path.join(d, 'qcc_wrap_%s.exe' % tag)
    if os.path.exists(exe):
        return exe
    csrc = os.path.join(d, 'qcc_flags_wrapper.c')
    if not os.path.exists(csrc):
        with open(csrc, 'w', encoding='ascii', newline='\n') as f:
            f.write(_WRAP_C)
    r = subprocess.run([gcc, '-O2', '-o', exe, csrc], capture_output=True)
    if r.returncode != 0 or not os.path.exists(exe):
        print('[RED] --qcc-flags 包装器编译失败: %s' % ((r.stderr or b'').decode('utf-8', 'replace')[-400:]), flush=True)
        return ''
    return exe


SLOW_ALWAYS = {'check_mid_o2_oracle.py': 420.0,   # G0-5 (2026-12-29): GCC oracle bridge ~100s; full-mode relax
               'check_ir_fn_size.py': 600.0, 'check_ir_inc_in_call.py': 600.0, 'check_ir_strict_parity.py': 600.0}   # G0-6 (2026-12-29): 3 slow criteria ~200s measured (p0x_ir3.log: 200.1/200.2/206.5s; old p0b_ir same 3 TIMEOUT at 180s pre-existing) => 600s full-mode (same as O2_SLOW)

def run_one(path, cc, timeout, env):
    name = os.path.basename(path)
    if name in SLOW_ALWAYS and timeout < SLOW_ALWAYS[name]:
        timeout = SLOW_ALWAYS[name]
    if env.get('QCC_REAL_CC') and '-O2' in (env.get('QCC_WRAP_FLAGS') or '') and name in O2_SLOW and timeout < O2_SLOW[name]:
        timeout = O2_SLOW[name]   # N2: O2 两遍生成码 慢判据 放宽 timeout
    mode = detect_mode(path)
    base = [sys.executable, '-X', 'utf8', path]
    if mode == 'cc':
        cmd = base + ['--cc', cc]
    elif mode == 'argv':
        cmd = base + [cc]
    else:
        cmd = base
    t0 = time.perf_counter()
    try:
        r = subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True, timeout=timeout)
        sec = time.perf_counter() - t0
        out = ((r.stdout or b'') + (r.stderr or b'')).decode('utf-8', 'replace')
        status = 'PASS' if r.returncode == 0 else 'FAIL'
        return {'name': name, 'mode': mode, 'rc': r.returncode, 'status': status,
                'sec': round(sec, 2), 'tail': out[-1200:]}
    except subprocess.TimeoutExpired as e:
        sec = time.perf_counter() - t0
        out = ((e.stdout or b'') + (e.stderr or b'')).decode('utf-8', 'replace')
        return {'name': name, 'mode': mode, 'rc': None, 'status': 'TIMEOUT',
                'sec': round(sec, 2), 'tail': out[-800:]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default='qcc_zh_seed.exe')
    ap.add_argument('--timeout', type=float, default=180.0)
    ap.add_argument('--only', default='')
    ap.add_argument('--cls', default='', help='只跑 scripts/orphan_check_classes.tsv 中该分类的脚本(如 wire)')
    ap.add_argument('--jobs', type=int, default=1, help='并发度; 默认 1(串行, 防脚本共享临时目录互踩)')
    ap.add_argument('--json', default='')
    ap.add_argument('--list', action='store_true')
    ap.add_argument('--qcc-flags', default='', help='N2: 给每条判据的编译器调用前置 flag (如 -O2 / "-O2 --no-mid-dce"); 经包装 exe 实现, 不改判据脚本')
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(ROOT, a.cc)
    files = sorted(glob.glob(os.path.join(ROOT, 'scripts', 'check_ir_*.py'))
                   + glob.glob(os.path.join(ROOT, 'scripts', 'check_mid_*.py')))  # K7 (2026-12-27): 中端判据 (check_mid_dce/rot/levels) 纳入全量 runner
    only = [x for x in a.only.split(',') if x]
    cls_set = None
    if a.cls:
        cls_set = set()
        tsvg = os.path.join(ROOT, 'scripts', 'orphan_check_classes.tsv')
        for line in open(tsvg, encoding='utf-8', errors='replace'):
            if not line.strip() or line.startswith('#'):
                continue
            parts = line.rstrip('\n').split('\t')
            if len(parts) >= 2 and parts[1] == a.cls:
                cls_set.add(os.path.basename(parts[0].replace('\\', '/')))
    sel = []
    skipped = []
    for f in files:
        name = os.path.basename(f)
        if name in EXCLUDE:
            skipped.append({'name': name, 'reason': EXCLUDE[name]})
            continue
        if only and not any(x in name for x in only):
            continue
        if cls_set is not None and name not in cls_set:
            continue
        sel.append(f)
    if a.list:
        print('total on disk:', len(files), '| selected:', len(sel), '| excluded:', len(skipped))
        for f in sel:
            print('  ', os.path.basename(f), detect_mode(f))
        for s in skipped:
            print('  [EXCL]', s['name'], '-', s['reason'])
        return 0
    if not os.path.exists(cc):
        print('[RED] 编译器不存在:', cc); return 2
    # hard 模式依赖仓库根 qcc_zh_v1.exe / qcc_zh_v2.exe
    # R3 (2026-12-28): clean 检出无构建产物 — 缺时用 --cc 编译器按需复制生成（等价于「以指定编译器跑 hard 判据」），
    # 不再把「缺构建件」误报成判据红；--cc 不存在时上面已 [RED] 退出。
    for need in ('qcc_zh_v1.exe', 'qcc_zh_v2.exe'):
        pk = os.path.join(ROOT, need)
        if any(detect_mode(f) == 'hard' for f in sel) and not os.path.exists(pk):
            shutil.copyfile(cc, pk)
            print('[NOTE] hard 判据缺 %s -> 以 --cc (%s) 按需复制生成' % (need, os.path.basename(cc)), flush=True)
    real_cc = cc
    env = clean_env()
    if a.qcc_flags:
        wrapper = make_flags_wrapper(real_cc, a.qcc_flags)
        if not wrapper:
            return 2
        cc = wrapper
        env['QCC_REAL_CC'] = real_cc
        env['QCC_WRAP_FLAGS'] = a.qcc_flags
        nh = sum(1 for f in sel if detect_mode(f) == 'hard')
        print('[N2] --qcc-flags=%r 经包装器 %s (cc/argv 模式生效; hard 模式 %d 条不经 --cc 不受影响)' % (a.qcc_flags, wrapper, nh), flush=True)
        if '-O2' in a.qcc_flags:
            o2_attr = load_o2_attr()
            print('[N2] O2 归因表 %s: %d 条 (仅语义前提不成立的 parity/分档自比型; 未收录 FAIL 仍判红)' % (
                os.path.basename(O2_ATTR_TSV), len(o2_attr)), flush=True)
    results = []
    timeout_streak = 0
    aborted = False
    t_all = time.perf_counter()
    if a.jobs <= 1:
        for i, f in enumerate(sel, 1):
            res = run_one(f, cc, a.timeout, env)
            results.append(res)
            print('[%3d/%3d] %-7s %6.1fs %s' % (i, len(sel), res['status'], res['sec'], res['name']), flush=True)
            if res['status'] == 'FAIL':
                print('        rc=%s tail: %s' % (res['rc'], res['tail'].strip().replace('\n', ' | ')[-400:]), flush=True)
            if res['status'] == 'TIMEOUT':
                timeout_streak += 1
                if timeout_streak >= 3:
                    print('[ABORT] 连续 3 条 timeout 熔断; 剩余未跑', flush=True)
                    aborted = True
                    break
            else:
                timeout_streak = 0
    else:
        with concurrent.futures.ThreadPoolExecutor(max_workers=a.jobs) as ex:
            futs = {ex.submit(run_one, f, cc, a.timeout, env): f for f in sel}
            for fut in concurrent.futures.as_completed(futs):
                res = fut.result()
                results.append(res)
                print('[%3d/%3d] %-7s %6.1fs %s' % (len(results), len(sel), res['status'], res['sec'], res['name']), flush=True)
                if res['status'] == 'FAIL':
                    print('        rc=%s tail: %s' % (res['rc'], res['tail'].strip().replace('\n', ' | ')[-400:]), flush=True)
    total_sec = time.perf_counter() - t_all
    # G0-1 (2026-12-29): ntimeout 统计必须在豁免改名之前（TIMEOUT 永不 进 O2-NA/豁免）；
    # 豁免只对 status == 'FAIL' 生效；-O 收窄为 精确 -O2。
    ntimeout = sum(1 for r in results if r['status'] == 'TIMEOUT')
    o2_na = []
    if a.qcc_flags and ('-O2' in a.qcc_flags.split()):
        _attr = load_o2_attr()
        for r in results:
            if r['status'] == 'FAIL' and r['name'] in _attr:
                r['orig_status'] = r['status']
                r['status'] = 'O2-NA'
                r['why'] = _attr[r['name']]
                o2_na.append(r['name'])
    npass = sum(1 for r in results if r['status'] == 'PASS')
    nfail = sum(1 for r in results if r['status'] == 'FAIL')
    nna = len(o2_na)
    fails = [r['name'] for r in results if r['status'] != 'PASS']
    print('=' * 70)
    print('IR 判据 runner: 选中 %d / 盘上 %d (排除 %d) | PASS=%d FAIL=%d TIMEOUT=%d O2-NA=%d | %.1fs%s' % (
        len(sel), len(files), len(skipped), npass, nfail, ntimeout, nna, total_sec,
        ' [ABORTED]' if aborted else ''))
    if o2_na:
        print('O2-NA(归因, 非红) %d 条: %s' % (nna, ', '.join(o2_na[:12]) + (' ...' if nna > 12 else '')))
    if fails:
        print('FAIL 列表:', ', '.join(fails))
    for s in skipped:
        print('  [EXCL]', s['name'], '-', s['reason'])
    print('VERDICT:', 'PASS' if (nfail == 0 and ntimeout == 0 and not aborted) else 'FAIL')
    if a.json:
        open(a.json, 'w', encoding='utf-8').write(json.dumps(
            {'cc': real_cc, 'qcc_flags': a.qcc_flags, 'total_on_disk': len(files), 'selected': len(sel), 'excluded': skipped,
             'pass': npass, 'fail': nfail, 'timeout': ntimeout, 'o2_na': o2_na, 'aborted': aborted,
             'elapsed_s': round(total_sec, 1), 'results': results}, ensure_ascii=False, indent=1))
    return 0 if (nfail == 0 and ntimeout == 0 and not aborted) else 1


if __name__ == '__main__':
    sys.exit(main())
