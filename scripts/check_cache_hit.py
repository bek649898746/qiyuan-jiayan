#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""S-3 判据: `--cache` 命中走 O(1) 编译器身份 (单伴 + exe 字节长 + 写时间) 而非 6MB 自哈希.

断言:
  1. 同源连续 `--cache` 第 2+ 次命中 (stderr `[CACHE] hit`), 命中墙钟 min-of-5 <= --limit-ms (默认 10ms);
  2. 缓存路径产物 与非缓存路径产物 逐字节一致 (`-c` 与 `-o hello` 各一对);
  3. 命中后删除产物再 `--cache`: 不得谎报 hit (须重新产出或非零退出) 且产物存在;
  4. 源变化 -> miss (键含源码哈希);
  5. 编译器 exe 文件属性 (写时间) 变化 -> miss (身份绑定 exe, 不误用旧缓存);
  6. `--cache-verify` 命中仍走 新鲜编译 对账。
"""
import argparse, hashlib, os, shutil, subprocess, sys, tempfile, time

TINY = "int main(void){return 0;}\n"
HELLO = '#include <stdio.h>\nint main(void){ printf("hello\\n"); return 0; }\n'

def sha(p):
    return hashlib.sha256(open(p, 'rb').read()).hexdigest() if os.path.exists(p) else 'MISSING'

def run(exe, args, cwd, timeout=120):
    t = time.perf_counter()
    r = subprocess.run([exe] + args, capture_output=True, cwd=cwd, timeout=timeout)
    ms = (time.perf_counter() - t) * 1000.0
    return ms, r, (r.stdout + r.stderr).decode('utf-8', 'replace')

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default='qcc_zh_seed.exe')
    ap.add_argument('--limit-ms', type=float, default=10.0)
    a = ap.parse_args()
    cc = os.path.abspath(a.cc)
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if not os.path.exists(cc):
        print('FAIL: cc not found:', cc); return 2
    td = tempfile.mkdtemp(prefix='qcc_cachehit_')
    ok = True
    try:
        tiny = os.path.join(td, 'tiny26.c'); hello = os.path.join(td, 'hello.c')
        open(tiny, 'w', encoding='ascii', newline='\n').write(TINY)
        open(hello, 'w', encoding='ascii', newline='\n').write(HELLO)

        for tag, src, extra, ext, expect_out in [
            ('tiny-c', tiny, ['-c'], '.o', None),
            ('hello-o', hello, [], '.exe', 'hello\n'),
        ]:
            out = os.path.join(td, tag + ext)
            for f in (out, out + '.qcckey', out + '.qccfresh'):
                if os.path.exists(f): os.remove(f)
            args = ['--cache'] + extra + [src, '-o', out]
            m1, r1, t1 = run(cc, args, root)
            hits = []
            for _ in range(5):
                m, r, t = run(cc, args, root)
                hits.append(m)
                if r.returncode != 0 or '[CACHE] hit' not in t:
                    ok = False; print(f'{tag}: hit rc={r.returncode} stderr={t.strip()[:160]}')
            hmin = min(hits)
            print(f'{tag}: miss {m1:.1f}ms rc={r1.returncode} | hit min {hmin:.1f}ms {[round(x,1) for x in hits]} limit {a.limit_ms:.0f}ms')
            if hmin > a.limit_ms:
                ok = False; print('  FAIL: hit min > limit')
            # non-cache reference
            outn = os.path.join(td, tag + '_nocache' + ext)
            if os.path.exists(outn): os.remove(outn)
            rn = subprocess.run([cc] + extra + [src, '-o', outn], capture_output=True, cwd=root, timeout=120)
            if rn.returncode != 0 or sha(out) != sha(outn) or sha(out) == 'MISSING':
                ok = False; print('  FAIL: cached product != non-cached product')
            else:
                print(f'  product sha256 {sha(out)[:16]} == non-cache: True')
            if expect_out is not None:
                rr = subprocess.run([out], capture_output=True, cwd=td, timeout=10)
                o = rr.stdout.decode('utf-8', 'replace')
                print(f'  run rc={rr.returncode} out={o!r}')
                if rr.returncode != 0 or o != expect_out:
                    ok = False

        # 3. delete product after hit -> must not claim hit without producing
        out = os.path.join(td, 'del.o')
        if os.path.exists(out): os.remove(out)
        for f in (out, out + '.qcckey'):
            if os.path.exists(f): os.remove(f)
        args = ['--cache', '-c', tiny, '-o', out]
        run(cc, args, root); run(cc, args, root)  # miss, then hit
        os.remove(out)
        m, r, t = run(cc, args, root)
        exists = os.path.exists(out)
        claimed = '[CACHE] hit' in t
        print(f'delete-product: rc={r.returncode} exists={exists} claimed_hit={claimed} out={t.strip()[:120]}')
        if exists is False or (claimed and not exists):
            ok = False; print('  FAIL: fake cached / product missing')

        # 4. source change -> miss
        src2 = os.path.join(td, 'srcchg.c')
        open(src2, 'w', encoding='ascii', newline='\n').write(TINY)
        out2 = os.path.join(td, 'srcchg.o')
        run(cc, ['--cache', '-c', src2, '-o', out2], root)
        m, r, t = run(cc, ['--cache', '-c', src2, '-o', out2], root)
        if '[CACHE] hit' not in t:
            ok = False; print('  FAIL: unchanged source did not hit:', t.strip()[:120])
        open(src2, 'w', encoding='ascii', newline='\n').write(TINY.replace('0', '1'))
        m, r, t = run(cc, ['--cache', '-c', src2, '-o', out2], root)
        print(f'source-change: rc={r.returncode} hit={"[CACHE] hit" in t} (expect miss)')
        if '[CACHE] hit' in t:
            ok = False; print('  FAIL: source change still hit')

        # 5. exe mtime change -> miss
        cc2 = os.path.join(td, 'cc_copy.exe')
        shutil.copyfile(cc, cc2)
        out3 = os.path.join(td, 'idchg.o')
        run(cc2, ['--cache', '-c', tiny, '-o', out3], root)
        m, r, t = run(cc2, ['--cache', '-c', tiny, '-o', out3], root)
        if '[CACHE] hit' not in t:
            ok = False; print('  FAIL: same exe second run did not hit:', t.strip()[:120])
        st = os.stat(cc2)
        os.utime(cc2, (st.st_atime + 10, st.st_mtime + 10))
        m, r, t = run(cc2, ['--cache', '-c', tiny, '-o', out3], root)
        print(f'exe-mtime-change: rc={r.returncode} hit={"[CACHE] hit" in t} (expect miss)')
        if '[CACHE] hit' in t:
            ok = False; print('  FAIL: exe mtime change still hit')

        # 6. --cache-verify
        out4 = os.path.join(td, 'ver.o')
        for f in (out4, out4 + '.qcckey', out4 + '.qccfresh'):
            if os.path.exists(f): os.remove(f)
        run(cc, ['--cache-verify', '-c', tiny, '-o', out4], root)
        m, r, t = run(cc, ['--cache-verify', '-c', tiny, '-o', out4], root)
        print(f'cache-verify: rc={r.returncode} tail={t.strip().replace(chr(10), " | ")[-160:]}')
        if r.returncode != 0 or '[CACHE] 验证' not in t:
            ok = False; print('  FAIL: cache-verify did not verify')
    finally:
        shutil.rmtree(td, ignore_errors=True)
    print('VERDICT:', 'PASS' if ok else 'FAIL')
    return 0 if ok else 1

if __name__ == '__main__':
    sys.exit(main())
