#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""check_peak_phases —— P0-BUD-1 分阶段峰值打点判据（蓝图 2026-12-29 · 虾米）。

驱动真实编译器（QCC_PEAK_PHASE=1，编译器内 峰报 动态 psapi.GetProcessMemoryInfo）：
  * 断言 阶段点 齐备：解析毕/布局起/布局毕/预建毕/终发起/终发毕/对象起/对象毕/尾旁起/尾旁毕；
  * 每点 打印 [PEAK] 点=.. 当前KB=.. 峰KB=.. 接子=.. 变量=.. 码位=..；
  * 外部 Job/Object 采样 全程 peak_commit ≤ 限（hello 64 / self 512）；
  * QCC_MEM_REPORT=1 的表清单：记录张数/合计（大区 reserve 字节）/最大表（预算账）。
用法:
  python scripts/check_peak_phases.py --cc qcc_zh_seed.exe [--only hello|self] [--flags=-O2] [--json out.json]
退出码: 0 = PASS / 1 = RED / 2 = 环境问题
"""
import argparse, ctypes, ctypes.wintypes as w, json, os, re, subprocess, sys, tempfile, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
psapi = ctypes.WinDLL('psapi', use_last_error=True)
k32 = ctypes.WinDLL('kernel32', use_last_error=True)
HELLO = '#include <stdio.h>\nint main(void){ printf("hello\\n"); return 0; }\n'
POINTS = ['解析毕', '布局起', '布局毕', '预建毕', '终发起', '终发毕', '对象起', '对象毕', '尾旁起', '尾旁毕']

class PMC(ctypes.Structure):
    _fields_ = [('cb', w.DWORD), ('PageFaultCount', w.DWORD), ('PeakWorkingSetSize', ctypes.c_size_t),
                ('WorkingSetSize', ctypes.c_size_t), ('QuotaPeakPagedPoolUsage', ctypes.c_size_t),
                ('QuotaPagedPoolUsage', ctypes.c_size_t), ('QuotaPeakNonPagedPoolUsage', ctypes.c_size_t),
                ('QuotaNonPagedPoolUsage', ctypes.c_size_t), ('PagefileUsage', ctypes.c_size_t),
                ('PeakPagefileUsage', ctypes.c_size_t), ('PrivateUsage', ctypes.c_size_t)]


def run_phase(cc, flags, timeout=600):
    env = dict(os.environ)
    for k in ('QCC_CODEGEN', 'QCC_TEST_BIN', 'QCC_DUMP', 'QCC_IR_STATS', 'QCC_DBG_TIME'):
        env.pop(k, None)
    env['QCC_PEAK_PHASE'] = '1'
    env['QCC_MEM_REPORT'] = '1'
    env['QCC_RT_PATH'] = os.path.join(ROOT, 'srclib', 'qcc_rt.c')
    wd = tempfile.mkdtemp(prefix='_peakphase_')
    src = os.path.join(wd, 'hello.c')
    open(src, 'w', encoding='ascii', newline='\n').write(HELLO)
    out = os.path.join(wd, 'out.exe')
    argv = [cc] + [x for x in flags.split() if x] + [src, '-o', out]
    t0 = time.time()
    logf = os.path.join(wd, 'phase_hello.log')
    with open(logf, 'wb') as lf:
        p = subprocess.Popen(argv, cwd=ROOT, env=env, stdout=lf, stderr=subprocess.STDOUT)
        peak = 0
        h = k32.OpenProcess(0x0400 | 0x0010, False, p.pid)
        pmc = PMC(); pmc.cb = ctypes.sizeof(PMC)
        while p.poll() is None:
            if time.time() - t0 > timeout:
                p.kill(); break
            if h and psapi.GetProcessMemoryInfo(h, ctypes.byref(pmc), pmc.cb):
                if pmc.PeakPagefileUsage > peak:
                    peak = pmc.PeakPagefileUsage
            time.sleep(0.002)
        if h:
            k32.CloseHandle(h)
        p.wait()
    txt = open(logf, 'rb').read().decode('utf-8', 'replace')
    pts = {}
    for l in txt.splitlines():
        m = re.match(r'\[PEAK\] 点=(\S+) 当前KB=(\d+) 峰KB=(\d+) 接子=(\d+) 变量=(\d+) 码位=(\d+)', l)
        if m:
            pts[m.group(1)] = {'cur_kb': int(m.group(2)), 'peak_kb': int(m.group(3)),
                               'nodes': int(m.group(4)), 'vars': int(m.group(5)), 'code': int(m.group(6))}
    mems = [l for l in txt.splitlines() if l.startswith('[MEM] 表 ')]
    tables = {}
    for l in mems:
        m = re.match(r'\[MEM\] 表 (\S+) 字节=(\d+)', l)
        if m:
            tables[m.group(1)] = max(tables.get(m.group(1), 0), int(m.group(2)))
    return {'rc': p.returncode, 'elapsed_s': round(time.time() - t0, 1), 'peak_commit_mb': round(peak / 1048576.0, 1),
            'points': pts, 'mem_tables': len(tables), 'mem_reserve_mb': round(sum(tables.values()) / 1048576.0, 1),
            'top_tables': sorted(((v, k) for k, v in tables.items()), reverse=True)[:8],
            'err_tail': '\n'.join(txt.splitlines()[-3:])[-300:]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default='qcc_zh_seed.exe')
    ap.add_argument('--only', choices=['hello', 'self'], default=None)
    ap.add_argument('--flags', default='')
    ap.add_argument('--hello-limit-mb', type=float, default=64.0)
    ap.add_argument('--self-limit-mb', type=float, default=512.0)
    ap.add_argument('--json', default='')
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(ROOT, a.cc)
    if not os.path.exists(cc):
        print('[RED] 缺编译器:', cc); return 2
    wd = tempfile.mkdtemp(prefix='_peakphase_')
    bad = []
    res = {'cc': os.path.basename(cc), 'flags': a.flags, 'probes': {}}
    # 自编译主源 作为 self：需要单独构造（run_phase 默认 hello）；支持 self 用临时 main 源码路径
    def run_self():
        env = dict(os.environ)
        for k in ('QCC_CODEGEN', 'QCC_TEST_BIN', 'QCC_DUMP', 'QCC_IR_STATS', 'QCC_DBG_TIME'):
            env.pop(k, None)
        env['QCC_PEAK_PHASE'] = '1'; env['QCC_MEM_REPORT'] = '1'; env['QCC_RT_PATH'] = os.path.join(ROOT, 'srclib', 'qcc_rt.c')
        out = os.path.join(wd, 'self.exe')
        argv = [cc] + [x for x in a.flags.split() if x] + [os.path.join(ROOT, 'srclib_jiayan', 'qcc_zh.jy'), '-o', out]
        t0 = time.time()
        logf = os.path.join(wd, 'phase_self.log')
        with open(logf, 'wb') as lf:
            p = subprocess.Popen(argv, cwd=ROOT, env=env, stdout=lf, stderr=subprocess.STDOUT)
            peak = 0
            h = k32.OpenProcess(0x0400 | 0x0010, False, p.pid)
            pmc = PMC(); pmc.cb = ctypes.sizeof(PMC)
            while p.poll() is None:
                if time.time() - t0 > 600:
                    p.kill(); break
                if h and psapi.GetProcessMemoryInfo(h, ctypes.byref(pmc), pmc.cb) and pmc.PeakPagefileUsage > peak:
                    peak = pmc.PeakPagefileUsage
                time.sleep(0.002)
            if h:
                k32.CloseHandle(h)
            p.wait()
        txt = open(logf, 'rb').read().decode('utf-8', 'replace')
        pts = {}
        for l in txt.splitlines():
            m = re.match(r'\[PEAK\] 点=(\S+) 当前KB=(\d+) 峰KB=(\d+) 接子=(\d+) 变量=(\d+) 码位=(\d+)', l)
            if m:
                pts[m.group(1)] = {'cur_kb': int(m.group(2)), 'peak_kb': int(m.group(3)),
                                   'nodes': int(m.group(4)), 'vars': int(m.group(5)), 'code': int(m.group(6))}
        mems = [l for l in txt.splitlines() if l.startswith('[MEM] 表 ')]
        tables = {}
        for l in mems:
            m = re.match(r'\[MEM\] 表 (\S+) 字节=(\d+)', l)
            if m:
                tables[m.group(1)] = max(tables.get(m.group(1), 0), int(m.group(2)))
        return {'rc': p.returncode, 'elapsed_s': round(time.time() - t0, 1), 'peak_commit_mb': round(peak / 1048576.0, 1),
                'points': pts, 'mem_tables': len(tables), 'mem_reserve_mb': round(sum(tables.values()) / 1048576.0, 1),
                'top_tables': sorted(((v, k) for k, v in tables.items()), reverse=True)[:8],
                'err_tail': '\n'.join(txt.splitlines()[-3:])[-300:]}

    if a.only in (None, 'hello'):
        r = run_phase(cc, a.flags)
        res['probes']['hello'] = r
        miss = [x for x in POINTS if x not in r['points']]
        if r['rc'] != 0:
            bad.append('hello rc=%d %s' % (r['rc'], r['err_tail']))
        if miss:
            bad.append('hello 缺阶段点: %s' % miss)
        if r['peak_commit_mb'] > a.hello_limit_mb:
            bad.append('hello peak %.1f > %.0f' % (r['peak_commit_mb'], a.hello_limit_mb))
        print('hello rc=%s peak=%.1fMB points=%d/%d tables=%d elapsed=%.1fs' % (
            r['rc'], r['peak_commit_mb'], len(r['points']), len(POINTS), r['mem_tables'], r['elapsed_s']))
        for k in POINTS:
            if k in r['points']:
                q = r['points'][k]
                print('   %-6s cur=%7.1fMB peak=%7.1fMB nodes=%d code=%d' % (
                    k, q['cur_kb'] / 1024.0, q['peak_kb'] / 1024.0, q['nodes'], q['code']))
    if a.only in (None, 'self'):
        r = run_self()
        res['probes']['self'] = r
        miss = [x for x in POINTS if x not in r['points']]
        if r['rc'] != 0:
            bad.append('self rc=%d %s' % (r['rc'], r['err_tail']))
        if miss:
            bad.append('self 缺阶段点: %s' % miss)
        if r['peak_commit_mb'] > a.self_limit_mb:
            bad.append('self peak %.1f > %.0f' % (r['peak_commit_mb'], a.self_limit_mb))
        print('self  rc=%s peak=%.1fMB points=%d/%d tables=%d reserve=%.1fMB elapsed=%.1fs' % (
            r['rc'], r['peak_commit_mb'], len(r['points']), len(POINTS), r['mem_tables'], r['mem_reserve_mb'], r['elapsed_s']))
        for k in POINTS:
            if k in r['points']:
                q = r['points'][k]
                print('   %-6s cur=%7.1fMB peak=%7.1fMB nodes=%d code=%d' % (
                    k, q['cur_kb'] / 1024.0, q['peak_kb'] / 1024.0, q['nodes'], q['code']))
        if r['top_tables']:
            print('   top tables (reserve MB): ' + ', '.join('%s=%.1f' % (n, b / 1048576.0) for b, n in r['top_tables'][:5]))
    if a.json:
        open(a.json, 'w', encoding='utf-8').write(json.dumps(res, ensure_ascii=False, indent=1))
    if bad:
        print('== 分阶段峰值判据: FAIL ==')
        for x in bad:
            print('  -', x)
        return 1
    print('== 分阶段峰值判据: PASS ==')
    return 0


if __name__ == '__main__':
    sys.exit(main())
