#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""check_crash_guard.py — S0-2 崩溃敏感测试护栏判据

验证 `scripts/guarded_run.py` 在真实 qcc 产物上：
  1. 连续崩溃探针（野指针 0x1000）→ 连续 3 次崩溃即停（total=3 <= 5），每次峰值 commit <100MB；
  2. 挂死探针（死循环）→ 单次 timeout 到点杀，≤3 次连续 timeout 后停，无孤儿进程；
  3. 内存超限探针（申请并触碰 128MB）→ Job 64MB 硬上限生效，峰值不越界；
  4. 跑完后无同名残留进程；无 >100MB 的测试文件产生。

用法: python -X utf8 scripts\\check_crash_guard.py --cc qcc_zh_seed.exe [--json out.json]
退出码: 0 = PASS / 1 = FAIL / 2 = 环境错误
"""
import argparse
from qcc_codegen import ENV_VAR as _QCGEN  # 唯一真源 (qcc_codegen_single_check)
import ctypes
import ctypes.wintypes as w
import json
import os
import shutil
import subprocess
import sys
import tempfile

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from guarded_run import run_guarded, run_once  # noqa: E402

CRASH_SRC = r'''#include <stdio.h>
int main(void) {
    volatile int *p = (volatile int*)0x1000ULL;
    int v = *p;
    printf("READ_OK v=%d\n", v);
    return 0;
}
'''
HANG_SRC = r'''#include <stdio.h>
int main(void) {
    volatile unsigned long long i = 0;
    for (;;) { i = i + 1; }
    printf("%llu\n", i);
    return 0;
}
'''
MEM_SRC = r'''#include <stdio.h>
#include <stdlib.h>
int main(void) {
    int n = 128 * 1024 * 1024;
    int i;
    char *p = (char*)malloc(n);
    if (!p) { printf("ALLOC_NULL\n"); return 2; }
    for (i = 0; i < n; i = i + 4096) p[i] = 1;
    printf("TOUCHED_ALL\n");
    return 0;
}
'''


def compile_probe(cc, wd, name, src):
    cpath = os.path.join(wd, name + '.c')
    exe = os.path.join(wd, name + '.exe')
    open(cpath, 'w', encoding='ascii', newline='\n').write(src)
    env = dict(os.environ)
    env['QCC_RT_PATH'] = os.path.join(ROOT, 'srclib', 'qcc_rt.c')
    for k in (_QCGEN, 'QCC_TEST_BIN', 'QCC_DBG_TIME', 'QCC_MEM_REPORT'):
        env.pop(k, None)
    r = subprocess.run([cc, cpath, '-o', exe], cwd=ROOT, env=env, capture_output=True, timeout=180)
    return r.returncode, exe, ((r.stdout or b'') + (r.stderr or b'')).decode('utf-8', 'replace')


def proc_alive(name):
    """Return count of processes whose exe basename == name (Toolhelp32 snapshot)."""
    TH32CS_SNAPPROCESS = 0x2
    class PROCESSENTRY32(ctypes.Structure):
        _fields_ = [('dwSize', w.DWORD), ('cntUsage', w.DWORD), ('th32ProcessID', w.DWORD),
                    ('th32DefaultHeapID', ctypes.c_size_t), ('th32ModuleID', w.DWORD),
                    ('cntThreads', w.DWORD), ('th32ParentProcessID', w.DWORD),
                    ('pcPriClassBase', ctypes.c_long), ('dwFlags', w.DWORD),
                    ('szExeFile', w.WCHAR * 260)]
    k32 = ctypes.WinDLL('kernel32', use_last_error=True)
    snap = k32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    cnt = 0
    if snap and int(snap) != -1:
        pe = PROCESSENTRY32()
        pe.dwSize = ctypes.sizeof(PROCESSENTRY32)
        ok = k32.Process32FirstW(snap, ctypes.byref(pe))
        while ok:
            if str(pe.szExeFile).lower() == name.lower():
                cnt += 1
            ok = k32.Process32NextW(snap, ctypes.byref(pe))
        k32.CloseHandle(snap)
    return cnt


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default='qcc_zh_seed.exe')
    ap.add_argument('--json', default='')
    a = ap.parse_args()
    cc = os.path.abspath(os.path.join(ROOT, a.cc)) if not os.path.isabs(a.cc) else a.cc
    if not os.path.exists(cc):
        print('[RED] 编译器不存在: %s' % cc)
        return 2
    wd = tempfile.mkdtemp(prefix='_crashguard_')
    bad = []
    res = {'cc': cc, 'probes': {}}
    try:
        # 1. crash storm probe: must stop at exactly 3 consecutive crashes
        rc, exe, txt = compile_probe(cc, wd, 'crash_low', CRASH_SRC)
        if rc != 0:
            print('[RED] crash_low compile rc=%s %s' % (rc, txt[-300:]))
            return 1
        g = run_guarded([exe], cwd=wd, timeout=5.0, max_consecutive_crash=3, max_total=5, mem_limit_mb=128)
        res['probes']['crash_low'] = g
        ok1 = (g['stop_reason'] == 'crash_fuse' and g['total'] == 3 and
               all(r['peak_commit_mb'] < 100.0 and not r['timed_out'] for r in g['runs']))
        print('crash_low  total=%d stop=%s peaks=%s  %s' % (
            g['total'], g['stop_reason'], [r['peak_commit_mb'] for r in g['runs']],
            'OK' if ok1 else 'FAIL'))
        if not ok1:
            bad.append('crash_low: %r' % g)
        if proc_alive(os.path.basename(exe)) != 0:
            bad.append('crash_low: orphan process remains')

        # 2. hang probe: timeout kills, stops at 3 consecutive timeouts
        rc, exe, txt = compile_probe(cc, wd, 'hang', HANG_SRC)
        if rc != 0:
            print('[RED] hang compile rc=%s %s' % (rc, txt[-300:]))
            return 1
        g = run_guarded([exe], cwd=wd, timeout=0.5, max_consecutive_crash=3, max_total=5, mem_limit_mb=128)
        res['probes']['hang'] = g
        ok2 = (g['stop_reason'] == 'crash_fuse' and g['total'] == 3 and
               all(r['timed_out'] for r in g['runs']))
        print('hang       total=%d stop=%s timeouts=%s  %s' % (
            g['total'], g['stop_reason'], [r['timed_out'] for r in g['runs']], 'OK' if ok2 else 'FAIL'))
        if not ok2:
            bad.append('hang: %r' % g)
        if proc_alive(os.path.basename(exe)) != 0:
            bad.append('hang: orphan process remains')

        # 3. memory cap probe: 64MB Job limit must bound peak commit even though probe touches 128MB
        rc, exe, txt = compile_probe(cc, wd, 'memhog', MEM_SRC)
        if rc != 0:
            print('[RED] memhog compile rc=%s %s' % (rc, txt[-300:]))
            return 1
        r = run_once([exe], cwd=wd, timeout=5.0, mem_limit_mb=64)
        res['probes']['memhog'] = r
        ok3 = (r['peak_commit_mb'] <= 80.0)
        print('memhog     rc=%s peak_commit=%.1fMB (job=64MB) out=%r  %s' % (
            r['rc'], r['peak_commit_mb'], r['out'].strip(), 'OK' if ok3 else 'FAIL'))
        if not ok3:
            bad.append('memhog: peak=%.1fMB > 80MB' % r['peak_commit_mb'])
        if proc_alive(os.path.basename(exe)) != 0:
            bad.append('memhog: orphan process remains')

        # 4. no giant files left in wd
        for root, _, files in os.walk(wd):
            for fn in files:
                p = os.path.join(root, fn)
                if os.path.getsize(p) > 100 * 1024 * 1024:
                    bad.append('giant file: %s' % p)
        res['verdict'] = 'PASS' if not bad else 'FAIL'
        res['errors'] = bad
        print('VERDICT: %s' % res['verdict'])
        if a.json:
            open(a.json, 'w', encoding='utf-8').write(json.dumps(res, ensure_ascii=False, indent=1))
        return 0 if not bad else 1
    finally:
        shutil.rmtree(wd, ignore_errors=True)


if __name__ == '__main__':
    sys.exit(main())
