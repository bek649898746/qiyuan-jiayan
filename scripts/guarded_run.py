#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""guarded_run.py — 崩溃敏感测试的进程护栏（S0-2）

事故教训（2026-12-24 20:20–20:44）：旧测试脚本 `subprocess.run([exe], capture_output=True)`
无 timeout、无崩溃熔断、无内存上限 —— 6 分钟崩 208 次，单进程 commit 冲到 35–36GB，把整机
commit（39.93GB）打满、桌面死机。

本模块提供唯一执行入口 `run_guarded()`：
  * 单次 timeout（到点杀，并关 Job → 进程树一起收尸，无孤儿）；
  * 连续 ≥3 次崩溃即停（max_consecutive_crash 默认 3）；
  * 单轮总运行次数 ≤5（max_total 默认 5）；
  * 进程内存上限（Job Object `JOB_OBJECT_LIMIT_PROCESS_MEMORY`，默认 256MB）＋峰值 commit 采样；
  * 退出码非 0 / 超时 / 触内存上限 均计为"崩溃"（timed_out 单独标记）。

用法（CLI）:
  python -X utf8 scripts\\guarded_run.py --timeout 10 --crash-fuse 3 --max-runs 5 --mem-mb 256 -- <exe> [args]
退出码: 0 = 护栏正常跑完且无崩溃 / 1 = 有崩溃或触发熔断 / 2 = 参数/环境错误
"""
import argparse
import ctypes
import ctypes.wintypes as w
import json
import os
import subprocess
import sys
import time

k32 = ctypes.WinDLL('kernel32', use_last_error=True)
psapi = ctypes.WinDLL('psapi', use_last_error=True)

JOB_OBJECT_LIMIT_PROCESS_MEMORY = 0x00000100
JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x00002000
JobObjectExtendedLimitInformation = 9

DEFAULT_TIMEOUT = 10.0
DEFAULT_CRASH_FUSE = 3
DEFAULT_MAX_RUNS = 5
DEFAULT_MEM_MB = 256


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


def make_job(mem_limit_bytes):
    h = k32.CreateJobObjectW(None, None)
    if not h:
        raise OSError('CreateJobObjectW failed: %d' % ctypes.get_last_error())
    info = EXT_LIMIT()
    info.Basic.LimitFlags = JOB_OBJECT_LIMIT_PROCESS_MEMORY | JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    info.ProcessMemoryLimit = mem_limit_bytes
    if not k32.SetInformationJobObject(h, JobObjectExtendedLimitInformation, ctypes.byref(info),
                                       ctypes.sizeof(EXT_LIMIT)):
        err = ctypes.get_last_error()
        k32.CloseHandle(h)
        raise OSError('SetInformationJobObject failed: %d' % err)
    return h


def run_once(cmd, cwd=None, timeout=DEFAULT_TIMEOUT, mem_limit_mb=DEFAULT_MEM_MB, env=None):
    job = make_job(int(mem_limit_mb * 1024 * 1024))
    t0 = time.time()
    p = subprocess.Popen(cmd, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    k32.AssignProcessToJobObject(job, ctypes.c_void_p(int(p._handle)))
    peak = 0
    timed_out = False
    killed = False
    h = k32.OpenProcess(0x0400 | 0x0010, False, p.pid)
    try:
        while p.poll() is None:
            if time.time() - t0 > timeout:
                timed_out = True
                p.kill()
                killed = True
                break
            if h:
                pmc = PMC()
                pmc.cb = ctypes.sizeof(PMC)
                if psapi.GetProcessMemoryInfo(h, ctypes.byref(pmc), pmc.cb):
                    if pmc.PeakPagefileUsage > peak:
                        peak = pmc.PeakPagefileUsage
            time.sleep(0.002)
    finally:
        if h:
            k32.CloseHandle(h)
        if killed and p.poll() is None:
            try:
                p.kill()
            except Exception:
                pass
        # KILL_ON_JOB_CLOSE: closing the job terminates any leftover children (no orphans)
        k32.CloseHandle(job)
    try:
        out, err = p.communicate(timeout=2)
    except Exception:
        out, err = b'', b''
    rc = p.wait()
    return {
        'rc': rc,
        'timed_out': timed_out,
        'peak_commit_mb': round(peak / 1048576.0, 1),
        'elapsed_s': round(time.time() - t0, 3),
        'out': (out or b'').decode('utf-8', 'replace')[-300:],
        'err': (err or b'').decode('utf-8', 'replace')[-300:],
    }


def run_guarded(cmd, cwd=None, timeout=DEFAULT_TIMEOUT, max_consecutive_crash=DEFAULT_CRASH_FUSE,
                max_total=DEFAULT_MAX_RUNS, mem_limit_mb=DEFAULT_MEM_MB, env=None):
    """Run cmd under timeout + crash fuse + total cap + memory cap.

    A "crash" = rc != 0 / timed_out / job memory limit hit (rc non-zero).
    Stop when consecutive crashes >= max_consecutive_crash OR total runs >= max_total.
    Returns dict with runs[], stop_reason ('crash_fuse' | 'max_total' | 'success'), total.
    """
    runs = []
    consecutive = 0
    stop_reason = 'max_total'
    for i in range(int(max_total)):
        r = run_once(cmd, cwd=cwd, timeout=timeout, mem_limit_mb=mem_limit_mb, env=env)
        runs.append(r)
        crashed = (r['rc'] != 0) or r['timed_out']
        if crashed:
            consecutive += 1
        else:
            consecutive = 0
        if consecutive >= int(max_consecutive_crash):
            stop_reason = 'crash_fuse'
            break
    else:
        stop_reason = 'max_total'
    if runs and all((r['rc'] == 0 and not r['timed_out']) for r in runs):
        stop_reason = 'success'
    return {'cmd': list(cmd), 'runs': runs, 'total': len(runs), 'stop_reason': stop_reason,
            'timeout_s': timeout, 'crash_fuse': max_consecutive_crash,
            'max_total': max_total, 'mem_limit_mb': mem_limit_mb}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--timeout', type=float, default=DEFAULT_TIMEOUT)
    ap.add_argument('--crash-fuse', type=int, default=DEFAULT_CRASH_FUSE)
    ap.add_argument('--max-runs', type=int, default=DEFAULT_MAX_RUNS)
    ap.add_argument('--mem-mb', type=int, default=DEFAULT_MEM_MB)
    ap.add_argument('--json', default='')
    ap.add_argument('cmd', nargs=argparse.REMAINDER)
    a = ap.parse_args()
    cmd = a.cmd
    if cmd and cmd[0] == '--':
        cmd = cmd[1:]
    if not cmd:
        print('usage: guarded_run.py [opts] -- <exe> [args]')
        return 2
    res = run_guarded(cmd, timeout=a.timeout, max_consecutive_crash=a.crash_fuse,
                      max_total=a.max_runs, mem_limit_mb=a.mem_mb)
    for i, r in enumerate(res['runs'], 1):
        print('run%d rc=%s timeout=%s peak_commit=%.1fMB elapsed=%.3fs out=%r' % (
            i, r['rc'], r['timed_out'], r['peak_commit_mb'], r['elapsed_s'], r['out'].strip()))
    print('SUMMARY total=%d stop=%s (fuse=%d max=%d timeout=%.1fs mem=%dMB)' % (
        res['total'], res['stop_reason'], a.crash_fuse, a.max_runs, a.timeout, a.mem_mb))
    if a.json:
        open(a.json, 'w', encoding='utf-8').write(json.dumps(res, ensure_ascii=False, indent=1))
    all_ok = all(r['rc'] == 0 and not r['timed_out'] for r in res['runs'])
    return 0 if all_ok else 1


if __name__ == '__main__':
    sys.exit(main())
