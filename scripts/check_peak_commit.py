#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""check_peak_commit.py — 补刀5 peak-commit 闸 (D1594 遗留; 与 2026-12-24 35GB commit 事故同族防回归)

断言 (Job Object 进程内存硬上限 + 峰值 commit 采样 = GetProcessMemoryInfo.PeakPagefileUsage):
  1. hello 编译: 编译器进程峰值 commit <= --hello-limit-mb (默认 64 MiB); 产物运行输出 `hello`.
  2. 自举量级: 同一编译器编译主源 `srclib_jiayan/qcc_zh.jy` 峰值 commit <= --self-limit-mb (默认 512 MiB), rc=0.
任何一项超限 / 超时即 FAIL。"自举 <=512 MiB (gcc 实测 487.7)" 口径来自 D1568 内存压缩五刀验收表 阶5.

用法:
  python -X utf8 scripts/check_peak_commit.py --cc qcc_zh_seed.exe [--json out.json] [--only hello|self]
退出: 0 PASS / 1 FAIL / 2 环境问题
"""
import argparse, ctypes, ctypes.wintypes as w, hashlib, json, os, shutil, struct, subprocess, sys, tempfile, time
from qcc_codegen import ENV_VAR as _QCGEN  # 唯一真源 (qcc_codegen_single_check)

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
k32 = ctypes.WinDLL('kernel32', use_last_error=True)
psapi = ctypes.WinDLL('psapi', use_last_error=True)
HELLO = '#include <stdio.h>\nint main(void){ printf("hello\\n"); return 0; }\n'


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


def run_monitored(argv, job_limit_bytes, timeout, cwd):
    hjob = k32.CreateJobObjectW(None, None)
    info = EXT_LIMIT()
    info.Basic.LimitFlags = 0x100  # JOB_OBJECT_LIMIT_PROCESS_MEMORY
    info.ProcessMemoryLimit = job_limit_bytes
    if not hjob or not k32.SetInformationJobObject(hjob, 9, ctypes.byref(info), ctypes.sizeof(EXT_LIMIT)):
        raise OSError('job setup failed: %d' % ctypes.get_last_error())
    t0 = time.time()
    env = dict(os.environ)
    for k in (_QCGEN, 'QCC_TEST_BIN', 'QCC_DBG_TIME', 'QCC_MEM_REPORT'):
        env.pop(k, None)
    p = subprocess.Popen(argv, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    k32.AssignProcessToJobObject(hjob, ctypes.c_void_p(int(p._handle)))
    peak = 0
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
            time.sleep(0.002)
    finally:
        if h:
            k32.CloseHandle(h)
        k32.CloseHandle(hjob)
    out, err = p.communicate()
    return {'rc': p.wait(), 'peak_commit_mb': round(peak / 1048576.0, 1),
            'timeout_killed': killed, 'elapsed_s': round(time.time() - t0, 2),
            'out': (out or b'').decode('utf-8', 'replace')[-300:],
            'err': (err or b'').decode('utf-8', 'replace')[-300:]}


def pe_bss_mb(path):
    """IR-4 (2026-12-30 虾米): 编译器 exe 的 PE `.bss` 实占（= 结构位 静态表 实占的 权威口径）。
    口径: PE 节表 `.bss` 的 VirtualSize（零初值静态段 在进程内 实占 提交页 的 上界）。
    只读 文件头，不改 任何判定/阈值（本报告 = peak 账 的 补项）。"""
    try:
        d = open(path, 'rb').read(65536)
        if d[:2] != b'MZ':
            return None
        e = struct.unpack_from('<I', d, 0x3c)[0]
        if d[e:e + 4] != b'PE\0\0':
            return None
        nsec = struct.unpack_from('<H', d, e + 6)[0]
        optsz = struct.unpack_from('<H', d, e + 20)[0]
        secoff = e + 24 + optsz
        tot = 0
        for i in range(nsec):
            p = secoff + i * 40
            nm = d[p:p + 8].rstrip(b'\0').decode('ascii', 'replace')
            vsz = struct.unpack_from('<I', d, p + 8)[0]
            if nm == '.bss':
                tot += vsz
        return {'bss_bytes': tot, 'bss_mb': round(tot / 1048576.0, 2)}
    except Exception:
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default='qcc_zh_seed.exe')
    ap.add_argument('--json', default='')
    ap.add_argument('--hello-limit-mb', type=float, default=64.0)
    ap.add_argument('--self-limit-mb', type=float, default=512.0)
    ap.add_argument('--only', choices=['hello', 'self'], default=None)
    ap.add_argument('--flags', default='', help='N7: 给编译器调用前置 flags (空格分隔, 如 -O2)')
    ap.add_argument('--n7', action='store_true', help='N7: 追加 -c 峰值/时间/体积、--repeat 2、--serve、预算 headroom 报告')
    a = ap.parse_args()
    flags_list = [x for x in a.flags.split() if x]
    cc = os.path.join(ROOT, a.cc) if not os.path.isabs(a.cc) else a.cc
    if not os.path.exists(cc):
        print('[RED] 编译器不存在: %s' % cc); return 2
    wd = tempfile.mkdtemp(prefix='_peakcommit_')
    res = {'cc': cc, 'cc_sha8': hashlib.sha256(open(cc, 'rb').read()).hexdigest()[:8].upper(),
           'flags': a.flags, 'hello_limit_mb': a.hello_limit_mb, 'self_limit_mb': a.self_limit_mb, 'probes': {}}
    bad = []
    bss = pe_bss_mb(cc)
    res['bss'] = bss
    if bss is not None:
        print('bss      编译器 .bss 实占=%.2fMB (%d B)  —— 结构位 静态表 BSS（前亥一 开 / 前亥二 关；IR-4 peak 账）' % (bss['bss_mb'], bss['bss_bytes']))
    try:
        if a.only in (None, 'hello'):
            src = os.path.join(wd, 'hello.c'); exe = os.path.join(wd, 'hello.exe')
            open(src, 'w', encoding='ascii', newline='\n').write(HELLO)
            r = run_monitored([cc] + flags_list + [src, '-o', exe], int(a.hello_limit_mb * 2 * 1048576), 60.0, ROOT)
            if r['rc'] == 0 and os.path.exists(exe):
                rr = subprocess.run([exe], capture_output=True, cwd=wd, timeout=10)
                r['run_rc'] = rr.returncode
                r['run_out'] = rr.stdout.decode('utf-8', 'replace')
            res['probes']['hello'] = r
            ok = (r['rc'] == 0 and not r['timeout_killed'] and r.get('run_out') == 'hello\n'
                  and r['peak_commit_mb'] <= a.hello_limit_mb)
            print('hello   compile rc=%s peak_commit=%.1fMB limit=%.0fMB headroom=%.1fMB out=%r  %s' % (
                r['rc'], r['peak_commit_mb'], a.hello_limit_mb, a.hello_limit_mb - r['peak_commit_mb'], r.get('run_out'), 'OK' if ok else 'FAIL'))
            if not ok:
                bad.append('hello: %r' % r)
        if a.only in (None, 'self'):
            src = os.path.join(ROOT, 'srclib_jiayan', 'qcc_zh.jy'); exe = os.path.join(wd, 'self.exe')
            r = run_monitored([cc] + flags_list + [src, '-o', exe], int(a.self_limit_mb * 2 * 1048576), (900.0 if '-O2' in flags_list else 300.0), ROOT)   # N7: O2 两遍生成码 self 需更长超时
            res['probes']['self'] = r
            ok = (r['rc'] == 0 and not r['timeout_killed'] and r['peak_commit_mb'] <= a.self_limit_mb)
            print('self    compile rc=%s peak_commit=%.1fMB limit=%.0fMB headroom=%.1fMB %.1fs  %s' % (
                r['rc'], r['peak_commit_mb'], a.self_limit_mb, a.self_limit_mb - r['peak_commit_mb'], r['elapsed_s'], 'OK' if ok else 'FAIL'))
            if not ok:
                bad.append('self: %r' % r)
        if a.n7:
            # ---- N7-a: -c 编译 (hello) 峰值/时间/体积（阈值同 64MB 不改）----
            src = os.path.join(wd, 'hello.c'); obj = os.path.join(wd, 'hello.o')
            r = run_monitored([cc] + flags_list + ['-c', src, '-o', obj], int(a.hello_limit_mb * 2 * 1048576), 60.0, ROOT)
            obj_sz = os.path.getsize(obj) if os.path.exists(obj) else 0
            r['obj_bytes'] = obj_sz
            res['probes']['hello_c'] = r
            ok = (r['rc'] == 0 and not r['timeout_killed'] and r['peak_commit_mb'] <= a.hello_limit_mb and obj_sz > 0)
            print('hello-c compile rc=%s peak_commit=%.1fMB limit=%.0fMB headroom=%.1fMB %.2fs obj=%dB  %s' % (
                r['rc'], r['peak_commit_mb'], a.hello_limit_mb, a.hello_limit_mb - r['peak_commit_mb'],
                r['elapsed_s'], obj_sz, 'OK' if ok else 'FAIL'))
            if not ok:
                bad.append('hello_c: %r' % r)
            # ---- N7-b: --repeat 2 (hello) 产物 sha 一致 + 表张数不增 (QCC_DBG_REENT 两次 张数 相同) ----
            exe_r = os.path.join(wd, 'hello_rep.exe')
            envr = dict(os.environ)
            envr['QCC_DBG_REENT'] = '1'
            for k in (_QCGEN, 'QCC_TEST_BIN'):
                envr.pop(k, None)
            rr = subprocess.run([cc] + flags_list + ['--repeat', '2', src, '-o', exe_r],
                                capture_output=True, cwd=ROOT, env=envr, timeout=120)
            rerr = (rr.stderr or b'').decode('utf-8', 'replace')
            reent = [l for l in rerr.splitlines() if '[REENT]' in l]
            tsz = []
            for l in reent:
                if '张数=' in l:
                    try:
                        tsz.append(int(l.split('张数=')[1].split()[0]))
                    except Exception:
                        pass
            rep_ok = (rr.returncode == 0 and os.path.exists(exe_r) and '[REPEAT]' in rerr)
            tbl_ok = (len(tsz) >= 2 and len(set(tsz)) == 1) if tsz else True
            ok = rep_ok and tbl_ok
            res['probes']['repeat2'] = {'rc': rr.returncode, 'reent_rows': reent[:4], 'table_counts': tsz,
                                        'repeat_line': [l for l in rerr.splitlines() if '[REPEAT]' in l][:2]}
            print('repeat2 rc=%s sha=%s tables=%r  %s' % (
                rr.returncode, (hashlib.sha256(open(exe_r, 'rb').read()).hexdigest()[:8] if os.path.exists(exe_r) else '-'),
                tsz, 'OK' if ok else 'FAIL'))
            if not ok:
                bad.append('repeat2: rc=%s tables=%r err=%r' % (rr.returncode, tsz, rerr[-300:]))
            # ---- N7-c: --serve (hello 两次) 产物 sha 一致 ----
            if os.name == 'nt':
                import queue as _q, threading as _th
                exe_sv = os.path.join(wd, 'hello_sv.exe')
                src_txt = HELLO
                sp = subprocess.Popen([cc] + flags_list + ['--serve'], cwd=ROOT, stdin=subprocess.PIPE,
                                      stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                      text=True, encoding='utf-8', errors='replace')
                sq = _q.Queue()

                def _rd():
                    for line in sp.stdout:
                        sq.put(line.rstrip('\n'))

                def _rde():
                    for _ in sp.stderr:
                        pass
                _th.Thread(target=_rd, daemon=True).start()
                _th.Thread(target=_rde, daemon=True).start()
                sv_hashes = []
                sv_ok = True
                for k in range(2):
                    if os.path.exists(exe_sv):
                        os.remove(exe_sv)
                    try:
                        sp.stdin.write(json.dumps({'cmd': 'compile', 'src': src_txt, 'out': exe_sv},
                                                  ensure_ascii=False, separators=(',', ':')) + '\n')
                        sp.stdin.flush()
                        resp = sq.get(timeout=60)
                    except Exception:
                        resp = ''
                    if '"ok":true' not in (resp or '').replace(' ', ''):
                        sv_ok = False
                        break
                    sv_hashes.append(hashlib.sha256(open(exe_sv, 'rb').read()).hexdigest()[:16])
                try:
                    sp.stdin.write(json.dumps({'cmd': 'quit'}) + '\n')
                    sp.stdin.flush()
                    sp.wait(timeout=10)
                except Exception:
                    sp.kill()
                ok = sv_ok and len(sv_hashes) == 2 and sv_hashes[0] == sv_hashes[1]
                res['probes']['serve'] = {'ok': sv_ok, 'hashes': sv_hashes}
                print('serve -O2 x2 hashes=%r  %s' % (sv_hashes, 'OK' if ok else 'FAIL'))
                if not ok:
                    bad.append('serve: %r' % (sv_hashes,))
            # ---- N7-d: tiny -c 时间预算报告 (记录, 不设硬阈) ----
            tiny = os.path.join(wd, 'tiny.c')
            open(tiny, 'w', encoding='ascii', newline='\n').write('int main(void){return 0;}\n')
            r_t = run_monitored([cc] + flags_list + ['-c', tiny, '-o', os.path.join(wd, 'tiny.o')],
                                int(a.hello_limit_mb * 2 * 1048576), 60.0, ROOT)
            res['probes']['tiny_c'] = r_t
            print('tiny-c  rc=%s peak_commit=%.1fMB %.3fs' % (r_t['rc'], r_t['peak_commit_mb'], r_t['elapsed_s']))
            if r_t['rc'] != 0 or r_t['timeout_killed']:
                bad.append('tiny_c: %r' % r_t)
        res['verdict'] = 'PASS' if not bad else 'FAIL'
        res['errors'] = bad
        print('VERDICT:', res['verdict'])
        if a.json:
            open(a.json, 'w', encoding='utf-8').write(json.dumps(res, ensure_ascii=False, indent=1))
        return 0 if not bad else 1
    finally:
        shutil.rmtree(wd, ignore_errors=True)


if __name__ == '__main__':
    sys.exit(main())
