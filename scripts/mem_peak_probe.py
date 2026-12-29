#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""mem_peak_probe.py — 编译器峰值内存 / 并发确定性 / PE 节表 探针（可复现量具）

为什么需要它（2026-11-23 · R822 内存议题）：
  · 编译器的崩溃来自 R822「全局表地址必须 < 4 GB」，而它的触发与**地址落点**有关，
    不是物理内存不足 ⟹ 用肉眼看「任务管理器」判断不了，必须量「私有提交峰值 + rc + SHA」。
  · 单个进程的量为：`.data` 节的 VirtualSize（零初始化静态大表）+ 表竞技场（~320×4MB 的
    VirtualAlloc）+ 堆/栈。`.data` 由 PE 节表直接读；另两项用内核维护的峰值计数器拿。

口径（与 plan §Risks 一致）：
  * **峰值私有提交** = `PROCESS_MEMORY_COUNTERS_EX.PeakPagefileUsage`（内核维护的峰值，
    不受采样间隔影响）；`PeakWorkingSetSize` 同时打出，供对照，不作为验收口径。
  * `--par N` 并发 N 路，每路独立 `.o`，逐路算 SHA256 ⟹ 同一文件各轮 SHA 必须全等。
  * 退出码与 stderr 里的 `R822` / `0xC0000005` 计数逐次统计。

用法：
  python scripts\\mem_peak_probe.py --pe qcc_zh_v3.exe
  python scripts\\mem_peak_probe.py --cc qcc_zh_v3.exe --src _t\\probe_and.c --mode ir --repeat 3
  python scripts\\mem_peak_probe.py --cc qcc_zh_v3.exe --src D:\\...\\deflate.c --inc D:\\... --mode ir --repeat 3 --par 4
"""
from qcc_codegen import ENV_VAR as _QCGEN
import argparse
import ctypes
import hashlib
import json
import os
import subprocess
import sys
import threading
import time
from ctypes import wintypes

sys.stdout.reconfigure(encoding='utf-8', errors='replace')

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# ---------------------------------------------------------------- PE 节表
def pe_sections(path):
    """返回 [(name, virtSize, rawSize, flags)] 与 ImageBase/堆栈预留等摘要。"""
    with open(path, 'rb') as f:
        d = f.read()
    e = int.from_bytes(d[0x3C:0x40], 'little')
    if d[e:e + 4] != b'PE\0\0':
        raise ValueError('not PE: %s' % path)
    coff = e + 4
    nsec = int.from_bytes(d[coff + 2:coff + 4], 'little')
    optsz = int.from_bytes(d[coff + 16:coff + 18], 'little')
    opt = coff + 20
    magic = int.from_bytes(d[opt:opt + 2], 'little')
    info = {'magic': hex(magic), 'bits': 64 if magic == 0x20B else 32}
    if magic == 0x20B:
        info['ImageBase'] = int.from_bytes(d[opt + 24:opt + 32], 'little')
        info['SizeOfImage'] = int.from_bytes(d[opt + 56:opt + 64], 'little')
        info['SizeOfStackReserve'] = int.from_bytes(d[opt + 72:opt + 80], 'little')
        info['SizeOfHeapReserve'] = int.from_bytes(d[opt + 80:opt + 88], 'little')
    sec = opt + optsz
    rows = []
    for i in range(nsec):
        o = sec + i * 40
        name = d[o:o + 8].rstrip(b'\0').decode('latin1')
        vs = int.from_bytes(d[o + 8:o + 12], 'little')
        va = int.from_bytes(d[o + 12:o + 16], 'little')
        rs = int.from_bytes(d[o + 16:o + 20], 'little')
        rp = int.from_bytes(d[o + 20:o + 24], 'little')
        ch = int.from_bytes(d[o + 36:o + 40], 'little')
        rows.append((name, vs, rs, ch, va, rp))
    return info, rows


def print_pe(path):
    info, rows = pe_sections(path)
    print('== PE %s ==' % os.path.basename(path))
    print('  %s  ImageBase=0x%X  SizeOfImage=0x%X  StackReserve=0x%X  HeapReserve=0x%X'
          % (info['magic'], info.get('ImageBase', 0), info.get('SizeOfImage', 0),
             info.get('SizeOfStackReserve', 0), info.get('SizeOfHeapReserve', 0)))
    print('  %-10s %14s %12s %10s' % ('name', 'virtSize', 'rawSize', 'flags'))
    for name, vs, rs, ch, va, rp in rows:
        print('  %-10s %14d %12d 0x%08X' % (name, vs, rs, ch))
    return info, rows


# ------------------------------------------------- 进程峰值（psapi，64 位结构）
psapi = ctypes.WinDLL('psapi', use_last_error=True)
k32 = ctypes.WinDLL('kernel32', use_last_error=True)


class PROCESS_MEMORY_COUNTERS_EX(ctypes.Structure):
    _fields_ = [
        ('cb', wintypes.DWORD),
        ('PageFaultCount', wintypes.DWORD),
        ('PeakWorkingSetSize', ctypes.c_size_t),
        ('WorkingSetSize', ctypes.c_size_t),
        ('QuotaPeakPagedPoolUsage', ctypes.c_size_t),
        ('QuotaPagedPoolUsage', ctypes.c_size_t),
        ('QuotaPeakNonPagedPoolUsage', ctypes.c_size_t),
        ('QuotaNonPagedPoolUsage', ctypes.c_size_t),
        ('PagefileUsage', ctypes.c_size_t),
        ('PeakPagefileUsage', ctypes.c_size_t),
        ('PrivateUsage', ctypes.c_size_t),
    ]


PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
SYNCHRONIZE = 0x00100000


def _counts(h):
    pmc = PROCESS_MEMORY_COUNTERS_EX()
    pmc.cb = ctypes.sizeof(pmc)
    if psapi.GetProcessMemoryInfo(h, ctypes.byref(pmc), pmc.cb):
        return pmc.PeakWorkingSetSize, pmc.PeakPagefileUsage
    return 0, 0


def run_one(cc, src, out, inc, mode, timeout=1800):
    """编译一次，返回 dict(rc, peak_ws, peak_priv, sha, r822, av, stderr_tail)。"""
    env = dict(os.environ)
    if mode == 'ir':
        env[_QCGEN] = 'ir'
    else:
        env[_QCGEN] = 'legacy'
    args = [cc, src, '-c', '-o', out]
    if inc:
        args += ['-I', inc]
    if os.path.exists(out):
        os.remove(out)
    t0 = time.time()
    p = subprocess.Popen(args, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    h = k32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION | SYNCHRONIZE, False, p.pid)
    peak_ws = peak_priv = 0
    # 双保险：内核峰值计数器为主，轮询兜底（30ms，与证据里写明的口径一致）
    while p.poll() is None:
        if h:
            ws, pv = _counts(h)
            if ws > peak_ws:
                peak_ws = ws
            if pv > peak_priv:
                peak_priv = pv
        if time.time() - t0 > timeout:
            p.kill()
            break
        time.sleep(0.03)
    if h:
        ws, pv = _counts(h)
        peak_ws = max(peak_ws, ws)
        peak_priv = max(peak_priv, pv)
        k32.CloseHandle(h)
    err = p.stderr.read().decode('utf-8', 'replace') if p.stderr else ''
    p.wait()
    sha = hashlib.sha256(open(out, 'rb').read()).hexdigest()[:16] if os.path.exists(out) else ''
    return {
        'rc': p.returncode,
        'peak_ws_mb': round(peak_ws / 1e6, 1),
        'peak_priv_mb': round(peak_priv / 1e6, 1),
        'sha': sha,
        'r822': err.count('R822'),
        'av': err.count('0xC0000005'),
        'secs': round(time.time() - t0, 1),
        'err_tail': err.strip()[-300:],
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', help='编译器 exe')
    ap.add_argument('--src', help='源文件')
    ap.add_argument('--inc', default='', help='-I 目录')
    ap.add_argument('--mode', default='ir', choices=['ir', 'legacy'])
    ap.add_argument('--repeat', type=int, default=1, help='轮数')
    ap.add_argument('--par', type=int, default=1, help='每轮并发路数')
    ap.add_argument('--out-dir', default='', help='产物目录（默认系统 temp）')
    ap.add_argument('--pe', default='', help='只解析该 exe 的 PE 节表')
    ap.add_argument('--json', default='', help='把结果写成 JSON')
    a = ap.parse_args()

    if a.pe:
        print_pe(os.path.join(ROOT, a.pe) if not os.path.isabs(a.pe) else a.pe)
        return 0

    if not a.cc or not a.src:
        print('缺 --cc / --src')
        return 2
    cc = os.path.join(ROOT, a.cc) if not os.path.isabs(a.cc) else a.cc
    src = os.path.join(ROOT, a.src) if not os.path.isabs(a.src) else a.src
    outdir = a.out_dir or os.path.join(os.environ.get('TEMP', '.'), 'mem_peak_probe')
    os.makedirs(outdir, exist_ok=True)
    tag = os.path.splitext(os.path.basename(src))[0]

    all_runs = []
    for rd in range(1, a.repeat + 1):
        results = [None] * a.par
        ths = []
        def worker(i):
            out = os.path.join(outdir, '%s_%s_r%d_%d.o' % (tag, a.mode, rd, i))
            results[i] = run_one(cc, src, out, a.inc, a.mode)
        for i in range(a.par):
            t = threading.Thread(target=worker, args=(i,))
            t.start()
            ths.append(t)
        for t in ths:
            t.join()
        shas = sorted(set(r['sha'] for r in results))
        rc_ok = all(r['rc'] == 0 for r in results)
        print('round %d: rc_ok=%s shas=%s' % (rd, rc_ok, shas))
        for i, r in enumerate(results):
            print('  [#%d] rc=%d WS=%7.1fMB PRIV=%7.1fMB sha=%s %4.1fs'
                  % (i, r['rc'], r['peak_ws_mb'], r['peak_priv_mb'], r['sha'], r['secs']))
            if r['err_tail']:
                print('        tail: %s' % r['err_tail'].replace('\n', ' | '))
        all_runs.append({'round': rd, 'results': results,
                         'rc_ok': rc_ok, 'sha_unique': len(shas) == 1 and shas[0] != ''})

    total = sum(len(x['results']) for x in all_runs)
    ok = sum(1 for x in all_runs for r in x['results'] if r['rc'] == 0)
    r822 = sum(r['r822'] for x in all_runs for r in x['results'])
    av = sum(r['av'] for x in all_runs for r in x['results'])
    privs = [r['peak_priv_mb'] for x in all_runs for r in x['results']]
    print('\nSUMMARY rc_ok=%d/%d  R822=%d  AV=%d  PRIV min/max=%.1f/%.1f MB'
          % (ok, total, r822, av, min(privs), max(privs)))
    verdict = (ok == total and r822 == 0 and av == 0 and all(x['sha_unique'] for x in all_runs))
    print('VERDICT: %s' % ('PASS' if verdict else 'FAIL'))

    if a.json:
        with open(a.json, 'w', encoding='utf-8') as f:
            json.dump({'cc': cc, 'src': src, 'mode': a.mode, 'repeat': a.repeat,
                       'par': a.par, 'runs': all_runs, 'ok': ok, 'total': total,
                       'r822': r822, 'av': av, 'verdict': verdict}, f,
                      ensure_ascii=False, indent=1)
        print('json:', a.json)
    return 0 if verdict else 1


if __name__ == '__main__':
    sys.exit(main())
