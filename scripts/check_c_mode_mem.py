#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""check_c_mode_mem.py — `-c` 模式编译主源的回归判据（内存硬上限 + 退出码）。

背景（2026-12-24 D1568 后续）：`qcc_zh_vN.exe -c srclib_jiayan/qcc_zh.jy` 曾以
`0xC0000005 @ 0x55b8b0` 崩掉，进程私有提交一路涨到 17~25 GB（撞系统提交上限）。
根因：`数据写值` 由 `无 字 数据写值[数据写容][8]` 改成 `无 字 (*数据写值)[8]` 后，
下标 `数据写值[i]` 被编译成「读 8 字节值当指针」（多一层解引用）⟹ `内存设置(读出的值,0,8)`
把「数据字节」当地址写 ⟹ 每写触发一次 VEH 4KB commit，累计 25 GB，读到 0 时写 0 地址崩。

本判据：
  * 给被测进程套 3 GB Job Object 硬上限（防再次把整机提交打满）；
  * 用 `-c` 编译主源，要求 rc == 0 且峰值私有提交 ≤ 512 MiB；
  * 用 `-c` 编译 hello，要求 rc == 0 且峰值私有提交 ≤ 64 MiB；
  * 对修前编译器（旧 exe）应 RED（rc=0xC0000005 / 触限被杀），修后 PASS。

用法:
  python -X utf8 scripts\\check_c_mode_mem.py --cc qcc_zh_v2.exe
  python -X utf8 scripts\\check_c_mode_mem.py --cc <path-to-old-exe> --json out.json
"""
import argparse, ctypes, ctypes.wintypes as w, json, os, subprocess, sys, tempfile, time

k32 = ctypes.WinDLL('kernel32', use_last_error=True)
psapi = ctypes.WinDLL('psapi', use_last_error=True)
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIMIT_GB = 3.0


class BASIC_LIMIT(ctypes.Structure):
    _fields_ = [('PerProcessUserTimeLimit', ctypes.c_longlong), ('PerJobUserTimeLimit', ctypes.c_longlong),
                ('LimitFlags', w.DWORD), ('MinimumWorkingSetSize', ctypes.c_size_t), ('MaximumWorkingSetSize', ctypes.c_size_t),
                ('ActiveProcessLimit', w.DWORD), ('Affinity', ctypes.c_size_t), ('PriorityClass', w.DWORD), ('SchedulingClass', w.DWORD)]


class IO_COUNTERS(ctypes.Structure):
    _fields_ = [('a', ctypes.c_ulonglong), ('b', ctypes.c_ulonglong), ('c', ctypes.c_ulonglong),
                ('d', ctypes.c_ulonglong), ('e', ctypes.c_ulonglong), ('f', ctypes.c_ulonglong)]


class EXT_LIMIT(ctypes.Structure):
    _fields_ = [('Basic', BASIC_LIMIT), ('Io', IO_COUNTERS), ('ProcessMemoryLimit', ctypes.c_size_t),
                ('JobMemoryLimit', ctypes.c_size_t), ('PeakProcessMemoryUsed', ctypes.c_size_t), ('PeakJobMemoryUsed', ctypes.c_size_t)]


class PMC(ctypes.Structure):
    _fields_ = [('cb', w.DWORD), ('PageFaultCount', w.DWORD), ('PeakWorkingSetSize', ctypes.c_size_t),
                ('WorkingSetSize', ctypes.c_size_t), ('QuotaPeakPagedPoolUsage', ctypes.c_size_t), ('QuotaPagedPoolUsage', ctypes.c_size_t),
                ('QuotaPeakNonPagedPoolUsage', ctypes.c_size_t), ('QuotaNonPagedPoolUsage', ctypes.c_size_t),
                ('PagefileUsage', ctypes.c_size_t), ('PeakPagefileUsage', ctypes.c_size_t), ('PrivateUsage', ctypes.c_size_t)]


def make_job(limit_bytes):
    h = k32.CreateJobObjectW(None, None)
    info = EXT_LIMIT()
    info.Basic.LimitFlags = 0x100  # JOB_OBJECT_LIMIT_PROCESS_MEMORY
    info.ProcessMemoryLimit = limit_bytes
    if not h or not k32.SetInformationJobObject(h, 9, ctypes.byref(info), ctypes.sizeof(EXT_LIMIT)):
        raise OSError('job setup failed: %d' % ctypes.get_last_error())
    return h


def run_one(exe, args, timeout):
    job = make_job(int(LIMIT_GB * 1024 ** 3))
    t0 = time.time()
    p = subprocess.Popen([exe] + args, cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    k32.AssignProcessToJobObject(job, ctypes.c_void_p(int(p._handle)))
    peak_priv = 0
    killed = False
    h = k32.OpenProcess(0x0400 | 0x0010, False, p.pid)
    try:
        while p.poll() is None:
            if time.time() - t0 > timeout:
                p.kill(); killed = True; break
            if h:
                pmc = PMC(); pmc.cb = ctypes.sizeof(PMC)
                if psapi.GetProcessMemoryInfo(h, ctypes.byref(pmc), pmc.cb):
                    if pmc.PeakPagefileUsage > peak_priv:
                        peak_priv = pmc.PeakPagefileUsage
            time.sleep(0.1)
    finally:
        if h:
            k32.CloseHandle(h)
        k32.CloseHandle(job)
    rc = p.wait()
    return {'rc': rc, 'peak_priv_mb': round(peak_priv / 1048576.0, 1), 'killed_by_timeout': killed,
            'elapsed_s': round(time.time() - t0, 1)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default='qcc_zh_v2.exe')
    ap.add_argument('--json', default='')
    a = ap.parse_args()
    cc = os.path.abspath(os.path.join(ROOT, a.cc)) if not os.path.isabs(a.cc) else a.cc
    if not os.path.exists(cc):
        print('FAIL: cc not found: %s' % cc); sys.exit(2)
    out_dir = tempfile.mkdtemp(prefix='_cchk_')
    main_out = os.path.join(out_dir, 'main.o')
    hello_out = os.path.join(out_dir, 'hello.o')
    main_r = run_one(cc, ['-c', 'srclib_jiayan/qcc_zh.jy', '-o', main_out], 300)
    hello_r = run_one(cc, ['-c', 'bench/hello.c', '-o', hello_out], 120)
    # exit code may be negative (Windows exception code) as returned by Python
    main_rc_ok = main_r['rc'] == 0
    hello_rc_ok = hello_r['rc'] == 0
    main_mem_ok = main_r['peak_priv_mb'] <= 512.0
    hello_mem_ok = hello_r['peak_priv_mb'] <= 64.0
    verdict = 'PASS' if (main_rc_ok and hello_rc_ok and main_mem_ok and hello_mem_ok) else 'FAIL'
    res = {'cc': cc, 'main_c': main_r, 'hello_c': hello_r, 'verdict': verdict}
    print('== check_c_mode_mem ==')
    print('  cc = %s' % cc)
    print('  -c main : rc=%s peak_priv=%.1fMB (<=512, rc==0)  %s' % (main_r['rc'], main_r['peak_priv_mb'], 'OK' if (main_rc_ok and main_mem_ok) else 'FAIL'))
    print('  -c hello: rc=%s peak_priv=%.1fMB (<=64, rc==0)   %s' % (hello_r['rc'], hello_r['peak_priv_mb'], 'OK' if (hello_rc_ok and hello_mem_ok) else 'FAIL'))
    print('VERDICT: %s' % verdict)
    if a.json:
        open(a.json, 'w', encoding='utf-8').write(json.dumps(res, ensure_ascii=False, indent=1))
    sys.exit(0 if verdict == 'PASS' else 1)


if __name__ == '__main__':
    main()
