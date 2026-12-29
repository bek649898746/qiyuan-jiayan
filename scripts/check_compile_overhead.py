#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""D1595 判据: 编译固定开销 (内建引言 按需惰性) 不得回退.

断言:
  1. 26B 源 `-c` min-of-3 墙钟 <= --limit-ms (默认 40ms; 目标 25ms 仅报告).
  2. `-o hello` 产物输出正确 `hello`.
  3. `--profile` 计数:
       - 无 # / 无导入 / 不含内建符号 的纯小源: 内建引言 段 0/13 (整段跳过), 编译产物运行正确;
       - 含 #include 的源: 内建引言 段 13/13, 宏 >= 1241, 词元 >= 7780 (与旧口径同, 不因惰性变小).
  4. 同一源两次 `-c` 产物逐字节一致.
"""
import argparse, hashlib, os, re, shutil, subprocess, sys, tempfile, time

TINY = "int main(void){return 0;}\n"
HELLO = '#include <stdio.h>\nint main(void){ printf("hello\\n"); return 0; }\n'

def timed(exe, args, cwd, n=3):
    ts = []
    last = None
    for _ in range(n):
        t = time.perf_counter()
        r = subprocess.run(args, capture_output=True, cwd=cwd, timeout=120)
        ts.append((time.perf_counter() - t) * 1000.0)
        last = r
        if r.returncode != 0:
            break
    return ts, last

def dec(b):
    return b.decode('utf-8', 'replace')

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default='qcc_zh_seed.exe')
    ap.add_argument('--limit-ms', type=float, default=40.0)
    ap.add_argument('--hello-base-ms', type=float, default=0.0,
                    help='可选: 同轮旧基线 -o hello min ms; >0 时断言不慢于基线')
    a = ap.parse_args()
    cc = os.path.abspath(a.cc)
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if not os.path.exists(cc):
        print('FAIL: cc not found:', cc); return 2
    td = tempfile.mkdtemp(prefix='qcc_overhead_')
    ok = True
    try:
        tiny = os.path.join(td, 'tiny26.c')
        hello = os.path.join(td, 'hello.c')
        open(tiny, 'w', encoding='ascii', newline='\n').write(TINY)
        open(hello, 'w', encoding='ascii', newline='\n').write(HELLO)
        assert os.path.getsize(tiny) == 26 or os.path.getsize(tiny) == 27

        # 1. tiny -c timing
        t_o = os.path.join(td, 'tiny.o')
        ts, r = timed(cc, [cc, '-c', tiny, '-o', t_o], root, 3)
        t_min = min(ts)
        print(f'tiny26 -c: {[round(x,1) for x in ts]} min={t_min:.1f}ms limit={a.limit_ms:.0f}ms')
        if r.returncode != 0:
            ok = False; print('  FAIL rc=', r.returncode, dec(r.stderr)[:200])
        if t_min > a.limit_ms:
            ok = False; print('  FAIL: min > limit')
        # determinism
        t_o2 = os.path.join(td, 'tiny2.o')
        r2 = subprocess.run([cc, '-c', tiny, '-o', t_o2], capture_output=True, cwd=root, timeout=120)
        h1 = hashlib.sha256(open(t_o, 'rb').read()).hexdigest() if os.path.exists(t_o) else 'MISSING'
        h2 = hashlib.sha256(open(t_o2, 'rb').read()).hexdigest() if os.path.exists(t_o2) else 'MISSING'
        print(f'tiny26 -c sha256 {h1[:16]} == {h2[:16]}: {h1 == h2 and h1 != "MISSING"}')
        if h1 != h2 or h1 == 'MISSING':
            ok = False

        # tiny exe run
        t_e = os.path.join(td, 'tiny.exe')
        re_ = subprocess.run([cc, tiny, '-o', t_e], capture_output=True, cwd=root, timeout=120)
        if re_.returncode != 0:
            ok = False; print('  FAIL tiny link rc=', re_.returncode, dec(re_.stderr)[:200])
        else:
            rr = subprocess.run([t_e], capture_output=True, cwd=td, timeout=10)
            print('tiny exe run rc=', rr.returncode)
            if rr.returncode != 0:
                ok = False

        # 2. hello -o
        h_e = os.path.join(td, 'hello.exe')
        ts_h, r_h = timed(cc, [cc, hello, '-o', h_e], root, 3)
        h_min = min(ts_h)
        print(f'hello -o: {[round(x,1) for x in ts_h]} min={h_min:.1f}ms')
        if r_h.returncode != 0:
            ok = False; print('  FAIL hello rc=', r_h.returncode, dec(r_h.stderr)[:200])
        else:
            rr = subprocess.run([h_e], capture_output=True, cwd=td, timeout=10)
            out = dec(rr.stdout)
            print('hello run rc=', rr.returncode, 'out=', repr(out))
            if rr.returncode != 0 or out != 'hello\n':
                ok = False
        if a.hello_base_ms > 0 and h_min > a.hello_base_ms * 1.05 + 2.0:
            ok = False; print(f'  FAIL hello slower than baseline {a.hello_base_ms:.1f}ms')

        # 3. profile counts
        def prof(src, kind, outname, extra=None):
            outp = os.path.join(td, outname)
            args = [cc, '--profile'] + (['-c'] if kind == 'c' else []) + (extra or []) + [src, '-o', outp]
            r = subprocess.run(args, capture_output=True, cwd=root, timeout=120)
            return dec(r.stdout + r.stderr)

        pt = prof(tiny, 'c', 'pt.o')
        m_tok = re.search(r'词元\s+(\d+)', pt)
        m_mac = re.search(r'宏\s+(\d+)', pt)
        m_pre = re.search(r'内建引言\s+(\d+)\s+\(段\s+(\d+)/13', pt)
        print('profile tiny: tok=%s mac=%s prelude=%s' % (
            m_tok.group(1) if m_tok else '?', m_mac.group(1) if m_mac else '?',
            ('on' if m_pre.group(1) != '0' else 'off') + (' 段 ' + m_pre.group(2) + '/13' if m_pre else '')))
        if not m_pre or m_pre.group(2) != '0':
            ok = False; print('  FAIL: tiny 源内建引言应为 段 0/13')

        ph = prof(hello, 'o', 'ph.exe')
        m_tok = re.search(r'词元\s+(\d+)', ph)
        m_mac = re.search(r'宏\s+(\d+)', ph)
        m_pre = re.search(r'内建引言\s+(\d+)\s+\(段\s+(\d+)/13', ph)
        tok = int(m_tok.group(1)) if m_tok else -1
        mac = int(m_mac.group(1)) if m_mac else -1
        print('profile hello: tok=%d mac=%d prelude=%s' % (
            tok, mac, ('on 段 ' + m_pre.group(2) + '/13') if m_pre else '?'))
        if not m_pre or m_pre.group(2) != '13':
            ok = False; print('  FAIL: hello 源内建引言应为 段 13/13')
        if mac < 1241 or tok < 7780:
            ok = False; print('  FAIL: hello 宏/词元 计数比旧口径(>=1241 / >=7780) 变小')

        # 4. 命令行 -D 宏 值 展开出 内建引言 标识符 (D1595-fix, 2026-12-25 虾米):
        #    引言需用 只扫 原始源 会 漏判 -D 值 (命宏前插 前插成 #define VAL CHAR_BIT) ⟹ -c 模式 不拼运行库时
        #    CHAR_BIT 报 A1001. 命令行宏 存在 ⟹ 必须 前插引言 (保守正确).
        cb = os.path.join(td, 'cb.c')
        open(cb, 'w', encoding='ascii', newline='\n').write('int main(void){ return VAL; }\n')
        cb_o = os.path.join(td, 'cb.o')
        r_d = subprocess.run([cc, '-c', '-DVAL=CHAR_BIT', cb, '-o', cb_o],
                             capture_output=True, cwd=root, timeout=120)
        ok_dc = (r_d.returncode == 0 and os.path.exists(cb_o))
        print('D probe: -c -DVAL=CHAR_BIT rc=%d obj=%s' % (r_d.returncode, os.path.exists(cb_o)))
        if not ok_dc:
            ok = False; print('  FAIL: -D 宏值展开出 内建引言 标识符 失败:', dec(r_d.stderr)[:160])
        else:
            cb_e = os.path.join(td, 'cb.exe')
            r_de = subprocess.run([cc, '-DVAL=CHAR_BIT', cb, '-o', cb_e],
                                  capture_output=True, cwd=root, timeout=120)
            if r_de.returncode != 0 or not os.path.exists(cb_e):
                ok = False; print('  FAIL: -D exe rc=%d %s' % (r_de.returncode, dec(r_de.stderr)[:160]))
            else:
                rr = subprocess.run([cb_e], capture_output=True, cwd=td, timeout=10)
                print('D probe: -DVAL=CHAR_BIT exe exit=%d (expect 8)' % rr.returncode)
                if rr.returncode != 8:
                    ok = False; print('  FAIL: -DVAL=CHAR_BIT 运行值 != 8')
        pd = prof(tiny, 'c', 'pd.o', ['-DVAL=CHAR_BIT'])
        m_pd = re.search(r'内建引言\s+(\d+)\s+\(段\s+(\d+)/13', pd)
        print('profile -D: prelude=%s' % (('on 段 ' + m_pd.group(2) + '/13') if m_pd else '?'))
        if not m_pd or m_pd.group(2) != '13':
            ok = False; print('  FAIL: -D 情形 内建引言 应为 段 13/13 (引言需用 须看 命宏数)')
    finally:
        shutil.rmtree(td, ignore_errors=True)
    print('VERDICT:', 'PASS' if ok else 'FAIL')
    return 0 if ok else 1

if __name__ == '__main__':
    sys.exit(main())
