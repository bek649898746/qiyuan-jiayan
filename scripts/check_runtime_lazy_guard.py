#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""check_runtime_lazy_guard.py — S0-1 运行库惰性提交 VEH 边界回归判据

背景（2026-12-24 事故）：
  运行库 `__qcc_lz_veh` 对任意 0xC0000005 做 `VirtualAlloc(addr & ~65535, 65536, MEM_COMMIT, 4)`。
  当故障地址 < 64KB 时 `addr & ~65535 == 0` ⟹ lpAddress = NULL ⟹ Windows 每次新分配 64KB
  （不是提交原页）；VEH 返回继续执行 → 原指令再故障 → 无限 64KB 分配循环 → 单进程 35–36GB
  打满 commit 上限（20:44 桌面死机）。
  修后：VEH 只在入口预约的 768MiB 竞技场区间 [base, base+0x30000000) 内提交；区间外返回 0
  （EXCEPTION_CONTINUE_SEARCH → 普通访问冲突 0xC0000005）。

本判据（真实编译器产物驱动，Job Object 256MB 硬上限 + 峰值 commit 采样）：
  1. 低地址野指针探针（0x1000）：必须 0xC0000005 退出，峰值 commit < 100 MB；
  2. 跨 64KB 堆探针：malloc(70000) 写入 → fwrite → 重新 malloc(70000) 不预触 → fread
     70000 字节逐字节校验（内核拷贝不走 VEH，依赖 __qcc_lz_ensure 主动提交）；
  3. 高地址野指针探针（0x881900000）：同样 0xC0000005 + 峰值 < 100 MB。

用法:
  python -X utf8 scripts\\check_runtime_lazy_guard.py --cc qcc_zh_seed.exe [--json out.json]
退出码: 0 = PASS / 1 = FAIL / 2 = 环境问题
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
import time

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
k32 = ctypes.WinDLL('kernel32', use_last_error=True)
psapi = ctypes.WinDLL('psapi', use_last_error=True)
LIMIT_MB = 256
VTIME_S = 10.0
WILD_CODES = (3221225477, -1073741819, 0xC0000005)


class BASIC_LIMIT(ctypes.Structure):
    _fields_ = [('PerProcessUserTimeLimit', ctypes.c_longlong), ('PerJobUserTimeLimit', ctypes.c_longlong),
                ('LimitFlags', w.DWORD), ('MinimumWorkingSetSize', ctypes.c_size_t),
                ('MaximumWorkingSetSize', ctypes.c_size_t), ('ActiveProcessLimit', w.DWORD),
                ('Affinity', ctypes.c_size_t), ('PriorityClass', w.DWORD), ('SchedulingClass', w.DWORD)]


class IO_COUNTERS(ctypes.Structure):
    _fields_ = [(x, ctypes.c_ulonglong) for x in 'abcdef']


class EXT_LIMIT(ctypes.Structure):
    _fields_ = [('Basic', BASIC_LIMIT), ('Io', IO_COUNTERS), ('ProcessMemoryLimit', ctypes.c_size_t),
                ('JobMemoryLimit', ctypes.c_size_t), ('PeakProcessMemoryUsed', ctypes.c_size_t),
                ('PeakJobMemoryUsed', ctypes.c_size_t)]


class PMC(ctypes.Structure):
    _fields_ = [('cb', w.DWORD), ('PageFaultCount', w.DWORD), ('PeakWorkingSetSize', ctypes.c_size_t),
                ('WorkingSetSize', ctypes.c_size_t), ('QuotaPeakPagedPoolUsage', ctypes.c_size_t),
                ('QuotaPagedPoolUsage', ctypes.c_size_t), ('QuotaPeakNonPagedPoolUsage', ctypes.c_size_t),
                ('QuotaNonPagedPoolUsage', ctypes.c_size_t), ('PagefileUsage', ctypes.c_size_t),
                ('PeakPagefileUsage', ctypes.c_size_t), ('PrivateUsage', ctypes.c_size_t)]


def make_job(limit_bytes):
    h = k32.CreateJobObjectW(None, None)
    info = EXT_LIMIT()
    info.Basic.LimitFlags = 0x100  # JOB_OBJECT_LIMIT_PROCESS_MEMORY
    info.ProcessMemoryLimit = limit_bytes
    if not h or not k32.SetInformationJobObject(h, 9, ctypes.byref(info), ctypes.sizeof(EXT_LIMIT)):
        raise OSError('job setup failed: %d' % ctypes.get_last_error())
    return h


def run_monitored(exe, args, timeout):
    job = make_job(LIMIT_MB * 1024 * 1024)
    t0 = time.time()
    p = subprocess.Popen([exe] + args, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    k32.AssignProcessToJobObject(job, ctypes.c_void_p(int(p._handle)))
    peak = 0
    last = 0
    killed = False
    h = k32.OpenProcess(0x0400 | 0x0010, False, p.pid)
    try:
        while p.poll() is None:
            if time.time() - t0 > timeout:
                p.kill()
                killed = True
                break
            if h:
                pmc = PMC()
                pmc.cb = ctypes.sizeof(PMC)
                if psapi.GetProcessMemoryInfo(h, ctypes.byref(pmc), pmc.cb):
                    if pmc.PeakPagefileUsage > peak:
                        peak = pmc.PeakPagefileUsage
                    last = pmc.PrivateUsage
            time.sleep(0.002)
    finally:
        if h:
            k32.CloseHandle(h)
        k32.CloseHandle(job)
    out, err = p.communicate()
    return {
        'rc': p.wait(),
        'peak_commit_mb': round(peak / 1048576.0, 1),
        'last_priv_mb': round(last / 1048576.0, 1),
        'timeout_killed': killed,
        'elapsed_s': round(time.time() - t0, 2),
        'out': (out or b'').decode('utf-8', 'replace')[-500:],
        'err': (err or b'').decode('utf-8', 'replace')[-500:],
    }


WILD_SRC = r'''#include <stdio.h>
int main(void) {
    volatile int *p = (volatile int*)%sULL;
    int v = *p;
    printf("READ_OK v=%%d\n", v);
    return 0;
}
'''

HEAP_SRC = r'''#include <stdio.h>
#include <stdlib.h>
int main(int argc, char **argv) {
    const char *path = (argc > 1) ? argv[1] : "heap64k.bin";
    int n = 70000;
    int i, wr, rd, bad = 0;
    char *w = (char*)malloc(n);
    char *b;
    FILE *f;
    if (!w) { printf("ALLOC_FAIL W\n"); return 2; }
    for (i = 0; i < n; i = i + 1) w[i] = (char)((i * 7 + 3) & 255);
    f = fopen(path, "wb");
    if (!f) { printf("OPEN_FAIL W\n"); return 3; }
    wr = (int)fwrite(w, 1, n, f);
    fclose(f);
    b = (char*)malloc(n);   /* fresh pages: fread is kernel copy, VEH is bypassed */
    if (!b) { printf("ALLOC_FAIL R\n"); return 4; }
    f = fopen(path, "rb");
    if (!f) { printf("OPEN_FAIL R\n"); return 5; }
    rd = (int)fread(b, 1, n, f);
    fclose(f);
    for (i = 0; i < n; i = i + 1) {
        int exp = (i * 7 + 3) & 255;
        if ((int)(unsigned char)b[i] != exp) {
            bad = bad + 1;
            if (bad < 3) printf("BAD at %d got=%d exp=%d\n", i, (int)(unsigned char)b[i], exp);
        }
    }
    printf("HEAP64K wr=%d rd=%d bad=%d first=%d last=%d\n", wr, rd, bad,
           (int)(unsigned char)b[0], (int)(unsigned char)b[n - 1]);
    return (wr == n && rd == n && bad == 0) ? 0 : 6;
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
    txt = ((r.stdout or b'') + (r.stderr or b'')).decode('utf-8', 'replace')
    return r.returncode, exe, txt


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default='qcc_zh_seed.exe')
    ap.add_argument('--json', default='')
    a = ap.parse_args()
    cc = os.path.abspath(os.path.join(ROOT, a.cc)) if not os.path.isabs(a.cc) else a.cc
    if not os.path.exists(cc):
        print('[RED] 编译器不存在: %s' % cc)
        return 2
    wd = tempfile.mkdtemp(prefix='_lzguard_')
    res = {'cc': cc, 'cc_sha8': '', 'limit_mb': LIMIT_MB, 'probes': {}}
    try:
        import hashlib
        res['cc_sha8'] = hashlib.sha256(open(cc, 'rb').read()).hexdigest()[:8].upper()
        bad = []

        # --- 1. low wild pointer: must be normal AV, peak commit < 100MB ---
        rc, exe, txt = compile_probe(cc, wd, 'wild_low', WILD_SRC % '0x1000')
        if rc != 0 or not os.path.exists(exe):
            print('[RED] wild_low compile rc=%s %s' % (rc, txt[-300:]))
            return 1
        r = run_monitored(exe, [], VTIME_S)
        res['probes']['wild_low'] = r
        ok1 = (r['rc'] in WILD_CODES) and (not r['timeout_killed']) and r['peak_commit_mb'] < 100.0
        print('wild_low  rc=%s peak_commit=%.1fMB timeout=%s  %s' % (
            r['rc'], r['peak_commit_mb'], r['timeout_killed'], 'OK' if ok1 else 'FAIL'))
        if not ok1:
            bad.append('wild_low: rc=%s peak=%.1fMB timeout=%s out=%r' % (
                r['rc'], r['peak_commit_mb'], r['timeout_killed'], r['out']))

        # --- 2. cross-64K heap via fread (kernel copy) ---
        rc, exe, txt = compile_probe(cc, wd, 'heap64k', HEAP_SRC)
        if rc != 0 or not os.path.exists(exe):
            print('[RED] heap64k compile rc=%s %s' % (rc, txt[-300:]))
            return 1
        data_path = os.path.join(wd, 'heap64k.bin')
        r = run_monitored(exe, [data_path], VTIME_S)
        res['probes']['heap64k'] = r
        ok2 = (r['rc'] == 0) and ('HEAP64K wr=70000 rd=70000 bad=0' in r['out'])
        print('heap64k   rc=%s out=%r  %s' % (r['rc'], r['out'].strip(), 'OK' if ok2 else 'FAIL'))
        if not ok2:
            bad.append('heap64k: rc=%s out=%r err=%r' % (r['rc'], r['out'], r['err']))

        # --- 3. high wild pointer: must also be normal AV, peak < 100MB ---
        rc, exe, txt = compile_probe(cc, wd, 'wild_hi', WILD_SRC % '0x881900000')
        if rc != 0 or not os.path.exists(exe):
            print('[RED] wild_hi compile rc=%s %s' % (rc, txt[-300:]))
            return 1
        r = run_monitored(exe, [], VTIME_S)
        res['probes']['wild_hi'] = r
        ok3 = (r['rc'] in WILD_CODES) and (not r['timeout_killed']) and r['peak_commit_mb'] < 100.0
        print('wild_hi   rc=%s peak_commit=%.1fMB timeout=%s  %s' % (
            r['rc'], r['peak_commit_mb'], r['timeout_killed'], 'OK' if ok3 else 'FAIL'))
        if not ok3:
            bad.append('wild_hi: rc=%s peak=%.1fMB timeout=%s out=%r' % (
                r['rc'], r['peak_commit_mb'], r['timeout_killed'], r['out']))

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
