# -*- coding: utf-8 -*-
"""check_elf_bench.py — ELF/Linux 侧 6-bench 基线与 parity 闸（B-6 · 2026-12-26 虾米）。

判据（全过 ⟹ rc=0）：
  1. 6 bench（loopsum/bitops/frames/ptrchain/bigbench/calls）用 `--target=elf`：
     默认 / qcc_codegen.ENV_VAR=ir 各编 ELF 可执行，WSL 运行 stdout+rc 与 WSL gcc -O0 全同（6/6）。
  2. 同源 `--target=elf -c` 两份 .o 字节逐字节相同（legacy↔IR 6/6，sha256）。
  3. Linux 几何均值 geo = geomean(min(qcc_default)/min(gcc -O0)) ≤ 1.10（WSL 实测，min-of-N，预热丢弃；2026-12-27 加固：每样本 5 连跑均值，降启动噪声）。

用法: python -X utf8 scripts/check_elf_bench.py --cc qcc_zh_seed.exe [--n 8] [--timeout 120] [--O2]
  --O2 (N3): 追加 `-O2` 档判据 —— 6 bench ELF `-O2` 可执行 WSL 运行输出/rc == gcc -O0（6/6）；
       `.o` `-O2 --no-mid-all` 与 默认（= -O1）`.o` 逐字节相等；`-O2 .o` 为 ELF64 ET_REL；
       记录 ELF `-O2` 6-bench geo（geomean(O2/gcc -O0)，报告项不设硬限）。
退出码: 0 PASS / 1 FAIL / 2 环境缺件
"""
import argparse
import hashlib
import io
import math
import os
import shlex
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'scripts'))
from qcc_codegen import ENV_VAR as _QCGEN  # noqa: E402

sys.stdout.reconfigure(encoding='utf-8', errors='replace')

BENCHES = ['loopsum', 'bitops', 'frames', 'ptrchain', 'bigbench', 'calls']
GEO_LIMIT = 1.10


def wsl_path(p):
    p = p.replace('\\', '/')
    if len(p) > 1 and p[1] == ':':
        return '/mnt/' + p[0].lower() + p[2:]
    return p


def wsl(cmd, timeout=300):
    r = subprocess.run(['wsl', '-e', 'bash', '-lc', cmd], capture_output=True, timeout=timeout)
    return r.returncode, (r.stdout or b'').decode('utf-8', 'replace'), (r.stderr or b'').decode('utf-8', 'replace')


def sha8(p):
    return hashlib.sha256(open(p, 'rb').read()).hexdigest()[:8]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(ROOT, 'qcc_zh_seed.exe'))
    ap.add_argument('--n', type=int, default=8)
    ap.add_argument('--outdir', default='')
    ap.add_argument('--O2', action='store_true', help='N3: 追加 -O2 档判据（6/6 eq + .o pair 字节 + 记录 O2 geo）')
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(ROOT, a.cc)
    if not os.path.exists(cc):
        print('[ERR] 缺件: %s' % cc); return 2
    out = a.outdir or tempfile.mkdtemp(prefix='elf_bench_')
    os.makedirs(out, exist_ok=True)
    env_def = dict(os.environ)
    for k in (_QCGEN, 'QCC_IR_STATS', 'QCC_DBG_FMAP', 'QCC_DBG_EMIT'):
        env_def.pop(k, None)
    env_def['QCC_RT_PATH'] = os.path.join(ROOT, 'srclib', 'qcc_rt.c')
    env_leg = dict(env_def); env_leg[_QCGEN] = 'legacy'
    env_ir = dict(env_def); env_ir[_QCGEN] = 'ir'
    wd = wsl_path(out)
    wroot = wsl_path(ROOT)
    bad = []
    ratios_def, ratios_ir = [], []
    ratios_o2 = []
    for b in BENCHES:
        src = os.path.join(ROOT, 'bench', b + '.c')
        ed = os.path.join(out, b + '_def.elf')
        ei = os.path.join(out, b + '_ir.elf')
        od = os.path.join(out, b + '_def.o')
        ol = os.path.join(out, b + '_leg.o')
        oi = os.path.join(out, b + '_ir.o')
        for p in (ed, ei, od, ol, oi):
            if os.path.exists(p):
                os.remove(p)
        r1 = subprocess.run([cc, src, '--target=elf', '-o', ed], cwd=ROOT, env=env_def, capture_output=True)
        r2 = subprocess.run([cc, src, '--target=elf', '-o', ei], cwd=ROOT, env=env_ir, capture_output=True)
        r3 = subprocess.run([cc, src, '--target=elf', '-c', '-o', od], cwd=ROOT, env=env_def, capture_output=True)
        r4 = subprocess.run([cc, src, '--target=elf', '-c', '-o', ol], cwd=ROOT, env=env_leg, capture_output=True)
        r5 = subprocess.run([cc, src, '--target=elf', '-c', '-o', oi], cwd=ROOT, env=env_ir, capture_output=True)
        if r1.returncode or r2.returncode or r3.returncode or r4.returncode or r5.returncode:
            print('[FAIL] %-9s 编译 rc=%d/%d/%d/%d/%d %s' % (b, r1.returncode, r2.returncode, r3.returncode, r4.returncode, r5.returncode,
                                                         (r5.stderr or b'').decode('utf-8', 'replace')[-160:]))
            bad.append('%s compile' % b); continue
        hd, hl, hi = sha8(od), sha8(ol), sha8(oi)
        obj_ok = (hd == hi == hl)
        print('[%s] %-9s .o def=%s legacy=%s ir=%s' % ('PASS' if obj_ok else 'FAIL', b, hd, hl, hi))
        if not obj_ok:
            bad.append('%s: .o DIFF def/leg/ir=%s/%s/%s' % (b, hd, hl, hi))
        # WSL: gcc -O0 + 运行三个可执行，输出与 rc 比对
        cmd = ('cd %s && chmod +x * 2>/dev/null || true; gcc -O0 -o %s_gcc %s/bench/%s.c || exit 3; '
               './%s_gcc > %s_gcc.out 2>&1; echo $? > %s_gcc.rc; '
               './%s_def.elf > %s_def.out 2>&1; echo $? > %s_def.rc; '
               './%s_ir.elf > %s_ir.out 2>&1; echo $? > %s_ir.rc') % (wd, b, wroot, b, b, b, b, b, b, b, b, b, b)
        rc, so, se = wsl(cmd, timeout=120)
        if rc != 0:
            print('[FAIL] %-9s WSL 运行失败 rc=%d %s' % (b, rc, se[-200:])); bad.append('%s wsl' % b); continue
        def rd(suf):
            return (io.open(os.path.join(out, b + suf + '.out'), encoding='utf-8', errors='replace').read(),
                    io.open(os.path.join(out, b + suf + '.rc'), encoding='utf-8', errors='replace').read().strip())
        og, rg = rd('_gcc'); od_, rd_ = rd('_def'); oi_, ri_ = rd('_ir')
        eq = (od_ == og and oi_ == og and rd_ == rg and ri_ == rg)
        print('[%s] %-9s run gcc=%r(def=%r ir=%r) rc gcc=%s def=%s ir=%s'
              % ('PASS' if eq else 'FAIL', b, og.strip()[:60], od_.strip()[:60], oi_.strip()[:60], rg, rd_, ri_))
        if not eq:
            bad.append('%s: 运行输出/rc 与 gcc 不同' % b)
        # 计时 min-of-N（各 2 次预热 + n 次计时；ns）
        def tmin(exe):
            # 量具加固 (2026-12-27): 每样本连续执行 5 次取均值 (us) — 压 单次 fork/exec 与调度噪声; min-of-(n+2) 与阈值 1.10 不变
            loop = 'for i in $(seq 1 %d); do t0=$(date +%%s%%N); for j in 1 2 3 4 5; do ./%s >/dev/null 2>&1 || true; done; t1=$(date +%%s%%N); echo $(( (t1-t0)/5000 )); done' % (a.n + 2, exe)
            rc2, so2, _ = wsl('cd %s && %s' % (wd, loop), timeout=600)
            vals = [int(x) for x in so2.split() if x.strip().isdigit()]
            return min(vals[a.n:] if len(vals) >= a.n + 2 else vals)
        td = tmin(b + '_def.elf'); ti = tmin(b + '_ir.elf'); tg = tmin(b + '_gcc')
        rat = td / tg if tg else 99.0
        rati = ti / tg if tg else 99.0
        ratios_def.append(rat); ratios_ir.append(rati)
        print('  time(us) gcc=%d def=%d ir=%d | ratio def=%.3f ir=%.3f' % (tg, td, ti, rat, rati))
        if a.O2:
            # N3 (2026-12-28): ELF -O2 档 —— 6 bench 运行==gcc -O0 / .o -O2 --no-mid-all == 默认(-O1) .o 字节 / -O2 .o 为 ELF64 ET_REL / 记录 O2 geo
            eo2 = os.path.join(out, b + '_o2.elf')
            oo2n = os.path.join(out, b + '_o2noall.o')
            oo2 = os.path.join(out, b + '_o2.o')
            for p in (eo2, oo2n, oo2):
                if os.path.exists(p):
                    os.remove(p)
            r6 = subprocess.run([cc, src, '--target=elf', '-O2', '-o', eo2], cwd=ROOT, env=env_def, capture_output=True)
            r7 = subprocess.run([cc, src, '--target=elf', '-c', '-O2', '-o', oo2], cwd=ROOT, env=env_def, capture_output=True)
            r8 = subprocess.run([cc, src, '--target=elf', '-c', '-O2', '--no-mid-all', '-o', oo2n], cwd=ROOT, env=env_def, capture_output=True)
            if r6.returncode or r7.returncode or r8.returncode:
                print('[FAIL] %-9s ELF -O2 编译 rc=%d/%d/%d %s' % (b, r6.returncode, r7.returncode, r8.returncode,
                                                                 (r8.stderr or b'').decode('utf-8', 'replace')[-160:]))
                bad.append('%s elf-o2 compile' % b); continue
            h2n = sha8(oo2n); h2o = sha8(oo2)
            pair_ok = (h2n == hd == hl)
            print('[%s] %-9s ELF -O2 .o: no-mid-all=%s default=%s legacy=%s (o2=%s)' % (
                'PASS' if pair_ok else 'FAIL', b, h2n, hd, hl, h2o))
            if not pair_ok:
                bad.append('%s: ELF .o -O2 --no-mid-all != 默认 .o (%s vs %s)' % (b, h2n, hd))
            et_ok = False
            try:
                eb = open(oo2, 'rb').read(64)
                et_ok = eb[:4] == b'\x7fELF' and int.from_bytes(eb[16:18], 'little') == 1
            except Exception:
                et_ok = False
            print('[%s] %-9s ELF -O2 .o 形态: %s' % ('PASS' if et_ok else 'FAIL', b, 'ELF64 ET_REL' if et_ok else 'unexpected'))
            if not et_ok:
                bad.append('%s: ELF -O2 .o 非 ET_REL' % b)
            rc6, so6, se6 = wsl('cd %s && chmod +x %s_o2.elf 2>/dev/null; ./%s_o2.elf > %s_o2.out 2>&1; echo $? > %s_o2.rc' % (wd, b, b, b, b), timeout=120)
            if rc6 != 0:
                print('[FAIL] %-9s ELF -O2 WSL 运行失败 rc=%d %s' % (b, rc6, se6[-160:])); bad.append('%s elf-o2 wsl' % b); continue
            oo2_, ro2_ = rd('_o2')
            eq2 = (oo2_ == og and ro2_ == rg)
            print('[%s] %-9s ELF -O2 run out=%r rc=%s (gcc out=%r rc=%s)' % (
                'PASS' if eq2 else 'FAIL', b, oo2_.strip()[:50], ro2_, og.strip()[:50], rg))
            if not eq2:
                bad.append('%s: ELF -O2 运行输出/rc 与 gcc 不同' % b)
            to = tmin(b + '_o2.elf')
            rat2 = to / tg if tg else 99.0
            ratios_o2.append(rat2)
            print('  time(us) ELF-O2=%d gcc=%d | ratio O2=%.3f' % (to, tg, rat2))
    if len(ratios_def) == len(BENCHES):
        geo = math.exp(sum(math.log(x) for x in ratios_def) / len(ratios_def))
        geoi = math.exp(sum(math.log(x) for x in ratios_ir) / len(ratios_ir))
        print('== Linux geo: default=%.3f ir=%.3f (limit %.2f) ==' % (geo, geoi, GEO_LIMIT))
        if geo > GEO_LIMIT:
            bad.append('Linux geo default=%.3f > %.2f' % (geo, GEO_LIMIT))
    if a.O2:
        if len(ratios_o2) == len(BENCHES):
            geo2 = math.exp(sum(math.log(x) for x in ratios_o2) / len(ratios_o2))
            print('== Linux geo -O2: %.3f (记录; 不设硬限) ==' % geo2)
        else:
            print('== Linux geo -O2: 未全 (有 bench 失败) ==')
    verdict = 'PASS' if not bad else 'FAIL'
    print('=== check_elf_bench: %s (bad=%d) outdir=%s ===' % (verdict, len(bad), out))
    for x in bad:
        print('  - ' + x)
    return 0 if not bad else 1


if __name__ == '__main__':
    sys.exit(main())
