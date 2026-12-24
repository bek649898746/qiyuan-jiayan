#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""GCC gold-standard bench B1–B5（G2.2 · 2026-12-20 重做 · 虾米）

B1 编译速度 : bench/hello.c · bench/min.c（qcc 两形态 vs gcc -O0/-O2/-Os）
              t0 = 外部墙钟（subprocess），t1 = QCC_DBG_TIME 内部合计 —— 两列分报
B2 编译阶段 : QCC_DBG_TIME 四阶段（词法+宏展开 / 解析 / 码生成 / 对象写）
              （不是 gcc 的 -ftime-report）
B3 运行速度 : bench/loopsum.c（qcc 两形态 vs gcc -O0/-O2/-Os）；result_equal = rc+stdout 真比较
B4 产物体积 : bench/hello.c 二进制字节
B5 正确性   : 51 语义锚（gcc -O0 逐字符）＋ result_equal

两形态（--opt-state）:
  off    直编：  <cc> src.c -o out.exe
  peep   -Opt 三段链：<cc> -S --no-meta → opt_zh --peep-only → asm_zh -o
  optfull -Opt 全通道三段链：<cc> -S → opt_zh → asm_zh -o

统计纪律: 前 --warmup 轮热身不计；--repeat 轮有效样本（默认 10）；median[95%CI]（bootstrap 2000）。
          n_samples >= 10 才 eligible_for_external=True。
文件命名: bench/reference_<qccsha8>_<opt态>_<gccver>_<n>.json 永不覆盖（n 自动递增）。
          json 含 opt_state / cc_sha256 / n_samples / argv / clock。

用法:
  python -X utf8 tools/gold_metrics.py --cc qcc_zh_v1.exe
  python -X utf8 tools/gold_metrics.py --cc qcc_zh_v1.exe --opt-state peep
  python -X utf8 tools/gold_metrics.py --cc qcc_zh_v1.exe --repeat 2 --warmup 0 --skip-anchors  # 冒烟
"""
import argparse
import datetime
import hashlib
import json
import os
import random
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import time

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BENCH = os.path.join(ROOT, 'bench')
RT = os.path.join(ROOT, 'srclib', 'qcc_rt.c')
OPT_ZH = os.path.join(ROOT, 'opt_zh.exe')
ASM_ZH = os.path.join(ROOT, 'asm_zh.exe')
GCC_FLAGS = ('O0', 'O2', 'Os')

sys.path.insert(0, os.path.join(ROOT, 'scripts'))
from qcc_codegen import ENV_VAR as _QCGEN  # noqa: E402


def clean_env(extra=None):
    env = dict(os.environ)
    env['QCC_RT_PATH'] = RT
    for k in list(env):
        if k.startswith('QCC_DBG') or k in ('QCC_DUMP', _QCGEN):
            env.pop(k, None)
    if extra:
        env.update(extra)
    return env


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def parse_time(stderr_text):
    """解析 QCC_DBG_TIME 两行 -> {phase: ms, '合计': ms, '总': ms, '词元': n}。"""
    out = {}
    for line in stderr_text.splitlines():
        s = line.strip()
        if not s.startswith('[TIME]'):
            continue
        for seg in s[6:].split():
            k, eq, v = seg.partition('=')
            if not eq:
                continue
            if v.endswith('ms'):
                try:
                    out[k] = float(v[:-2])
                except ValueError:
                    pass
            elif k == '词元':
                try:
                    out[k] = float(v)
                except ValueError:
                    pass
    return out


def stats(vals, unit='ms'):
    vals = [float(v) for v in vals]
    n = len(vals)
    if n == 0:
        return {'n': 0, 'median': None, 'mean': None, 'stdev': None, 'ci95': None, 'samples': []}
    med = statistics.median(vals)
    mean = statistics.mean(vals)
    sd = statistics.pstdev(vals) if n == 1 else statistics.stdev(vals)
    if n == 1:
        lo = hi = vals[0]
    else:
        rnd = random.Random(0)
        boots = []
        for _ in range(2000):
            boots.append(statistics.median(rnd.choices(vals, k=n)))
        boots.sort()
        lo = boots[int(0.025 * len(boots))]
        hi = boots[int(0.975 * len(boots))]
    return {
        'n': n,
        'median': round(med, 2),
        'mean': round(mean, 2),
        'stdev': round(sd, 2),
        'ci95': [round(lo, 2), round(hi, 2)],
        'samples': [round(v, 2) for v in vals],
        'unit': unit,
    }


def parse_gcc_version():
    p = subprocess.run(['gcc', '--version'], capture_output=True)
    line = (p.stdout or b'').decode('utf-8', 'replace').splitlines()[0].strip()
    m = re.search(r'(\d+\.\d+(?:\.\d+)?)\s*$', line)
    if not m:
        m = re.search(r'(\d+\.\d+(?:\.\d+)?)', line)
    tag = ('gcc' + m.group(1)) if m else 'gcc_unknown'
    return line, tag


def _time_sample_cmd(cmd, env, parse_qcc=False):
    t = time.perf_counter()
    p = subprocess.run(cmd, capture_output=True, env=env)
    dt = (time.perf_counter() - t) * 1000.0
    if p.returncode != 0:
        err = (p.stderr or b'').decode('utf-8', 'replace')
        raise SystemExit('compile failed rc=%d: %s\n%s' % (p.returncode, cmd, err[:600]))
    ph = parse_time((p.stderr or b'').decode('utf-8', 'replace')) if parse_qcc else {}
    return dt, ph


def _three_stage_once(cc, src, out_exe, workdir, opt_state, env):
    """三段链一次：qcc -S → opt_zh → asm_zh。返回 (total_ms, steps_ms, qcc_phases)。"""
    if os.path.exists(workdir):
        shutil.rmtree(workdir)
    os.makedirs(workdir, exist_ok=True)
    asm_out = 'a.exe.asm'
    opt_out = 'o.asm'
    s_cmd = [cc, '-S'] + (['--no-meta'] if opt_state == 'peep' else []) + [src]
    t = time.perf_counter()
    r1 = subprocess.run(s_cmd, capture_output=True, cwd=workdir, env=env)
    step1 = (time.perf_counter() - t) * 1000.0
    if r1.returncode != 0:
        raise SystemExit('three-stage qcc -S failed rc=%d: %s\n%s' % (
            r1.returncode, s_cmd, (r1.stderr or b'').decode('utf-8', 'replace')[:600]))
    ph = parse_time((r1.stderr or b'').decode('utf-8', 'replace'))
    if not os.path.exists(os.path.join(workdir, asm_out)):
        raise SystemExit('three-stage: %s not produced in %s' % (asm_out, workdir))
    o_cmd = [OPT_ZH, asm_out, '-o', opt_out] + (['--peep-only'] if opt_state == 'peep' else [])
    t = time.perf_counter()
    r2 = subprocess.run(o_cmd, capture_output=True, cwd=workdir, env=env)
    step2 = (time.perf_counter() - t) * 1000.0
    if r2.returncode != 0:
        raise SystemExit('three-stage opt_zh failed rc=%d: %s' % (r2.returncode, o_cmd))
    a_cmd = [ASM_ZH, opt_out, '-o', os.path.abspath(out_exe)]
    t = time.perf_counter()
    r3 = subprocess.run(a_cmd, capture_output=True, cwd=workdir, env=env)
    step3 = (time.perf_counter() - t) * 1000.0
    if r3.returncode != 0:
        raise SystemExit('three-stage asm_zh failed rc=%d: %s' % (r3.returncode, a_cmd))
    return step1 + step2 + step3, {'qcc_S': step1, 'opt_zh': step2, 'asm_zh': step3}, ph


def compile_samples(cc, src, out_base, opt_state, warmup, repeat, env, tmp):
    """按形态跑编译（warmup 丢弃，repeat 入样）。返回 dict（t0/t1/四阶段/步骤）。"""
    t0s, t1s, totals, toks = [], [], [], []
    steps = {'qcc_S': [], 'opt_zh': [], 'asm_zh': []}
    phases = {}
    for i in range(warmup + repeat):
        out = os.path.join(tmp, '%s_%s_%d%s' % (os.path.basename(src), opt_state, i,
                                               '.exe' if src != 'min' else '.exe'))
        if opt_state == 'off':
            dt, ph = _time_sample_cmd([cc, src, '-o', out], env, parse_qcc=True)
        else:
            workdir = os.path.join(tmp, 's3_%s_%d' % (os.path.basename(src), i))
            dt, sm, ph = _three_stage_once(cc, src, out, workdir, opt_state, env)
            if i >= warmup:
                for k, v in sm.items():
                    steps[k].append(v)
        if i < warmup:
            continue
        t0s.append(dt)
        if '合计' in ph:
            t1s.append(ph['合计'])
        if '总' in ph:
            totals.append(ph['总'])
        if '词元' in ph:
            toks.append(ph['词元'])
        for k, v in ph.items():
            if k in ('词法+宏展开', '解析', '码生成', '对象写'):
                phases.setdefault(k, []).append(v)
    return {
        't0': stats(t0s),
        't1': stats(t1s) if t1s else None,
        'internal_total': stats(totals) if totals else None,
        'phases': {k: stats(v) for k, v in phases.items()},
        'tokens_median': statistics.median(toks) if toks else None,
        'steps': {k: stats(v) for k, v in steps.items()} if steps['qcc_S'] else None,
    }


def build_once(cc, src, out, opt_state, env, tmp):
    if opt_state == 'off':
        r = subprocess.run([cc, src, '-o', out], capture_output=True, env=env)
        if r.returncode != 0:
            raise SystemExit('compile failed rc=%d: %s\n%s' % (
                r.returncode, src, (r.stderr or b'').decode('utf-8', 'replace')[:600]))
    else:
        workdir = os.path.join(tmp, 'once_%s_%s' % (os.path.basename(src), opt_state))
        _three_stage_once(cc, src, out, workdir, opt_state, env)
    return out


def build_gcc(src, out, flag, env):
    r = subprocess.run(['gcc', '-' + flag, src, '-o', out], capture_output=True, env=env)
    if r.returncode != 0:
        raise SystemExit('gcc -%s failed: %s\n%s' % (flag, src, (r.stderr or b'').decode('utf-8', 'replace')[:600]))
    return out


def run_samples(exe, warmup, repeat, env):
    vals, rc, out = [], None, ''
    for i in range(warmup + repeat):
        t = time.perf_counter()
        try:
            p = subprocess.run([exe], capture_output=True, env=env, timeout=120)
            dt = (time.perf_counter() - t) * 1000.0
            rc = p.returncode
            out = (p.stdout or b'').decode('utf-8', 'replace')
        except subprocess.TimeoutExpired:
            dt = 120000.0
            rc = -9
            out = ''
        if i >= warmup:
            vals.append(dt)
    return stats(vals), rc, out


def gcc_compile_samples(src, out_base, flag, warmup, repeat, env, tmp):
    t0s = []
    for i in range(warmup + repeat):
        out = os.path.join(tmp, 'g_%s_%s_%d.exe' % (os.path.basename(src), flag, i))
        dt, _ = _time_sample_cmd(['gcc', '-' + flag, src, '-o', out], env, parse_qcc=False)
        if i >= warmup:
            t0s.append(dt)
    return stats(t0s)


def parse_anchors_out(text):
    res = {}
    for line in text.splitlines():
        if 'PASS=' in line:
            res['summary'] = line.strip()
        if 'FAIL=' in line and 'PASS=' in line:
            res['summary'] = line.strip()
    m = re.search(r'PASS=(\d+)', text)
    f = re.search(r'FAIL=(\d+)', text)
    res['pass'] = int(m.group(1)) if m else None
    res['fail'] = int(f.group(1)) if f else None
    res['tail'] = '\n'.join(text.strip().splitlines()[-5:])
    return res


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', required=True)
    ap.add_argument('--opt-state', choices=('off', 'peep', 'optfull'), default='off')
    ap.add_argument('--repeat', type=int, default=10, help='有效样本数（默认 10；>=10 才准进对外数字）')
    ap.add_argument('--warmup', type=int, default=2, help='热身轮数（不计入样本；默认 2）')
    ap.add_argument('--json', default=None, help='显式 JSON 路径（已存在则拒绝覆盖）')
    ap.add_argument('--bench-dir', default=BENCH)
    ap.add_argument('--rs1-src', default=None,
                    help='兼容旧：只跑单个 B3 程序源（缺省跑基准集 v2 suite）')
    ap.add_argument('--suite-srcs', default=None,
                    help='逗号分隔的 B3 基准集源；缺省 = loopsum,bigbench,calls,frames,bitops,ptrchain')
    ap.add_argument('--hello-src', default=os.path.join(BENCH, 'hello.c'))
    ap.add_argument('--min-src', default=os.path.join(BENCH, 'min.c'))
    ap.add_argument('--skip-anchors', action='store_true', help='跳过 B5 的 51 语义锚（冒烟用）')
    ap.add_argument('--anchors-ir', action='store_true', help='B5 额外跑 IR 路径（慢）')
    ap.add_argument('--anchors', action='store_true', help='兼容旧参数（默认已跑 51 语义锚）')
    a = ap.parse_args(argv)
    if a.repeat < 1 or a.warmup < 0:
        ap.error('--repeat 必须 >=1，--warmup 必须 >=0')
    if not os.path.exists(a.cc):
        ap.error('--cc 不存在: %s' % a.cc)
    if a.opt_state != 'off':
        for p in (OPT_ZH, ASM_ZH):
            if not os.path.exists(p):
                ap.error('三段链需要 %s（缺失）' % p)

    started = time.time()
    clock_start = datetime.datetime.now().astimezone().isoformat(timespec='seconds')
    env = clean_env({'QCC_DBG_TIME': '1'})   # t1 分报：QCC_DBG_TIME 内部合计
    env_run = clean_env()
    tmp = tempfile.mkdtemp(prefix='gold_metrics_')
    try:
        cc_abs = os.path.abspath(a.cc)
        cc_sha = sha256_file(cc_abs)
        cc_sha8 = cc_sha[:8].upper()
        gcc_line, gcc_tag = parse_gcc_version()
        hello = os.path.abspath(a.hello_src)
        mn = os.path.abspath(a.min_src)

        # ---- B1 compile speed + B2 phases（同一批样本）----
        b1, b2 = {'sources': {}}, {'source': 'QCC_DBG_TIME', 'phases': {}, 'sources': {}}
        for tag, src in (('hello', hello), ('min', mn)):
            q = compile_samples(cc_abs, src, os.path.join(tmp, tag), a.opt_state,
                                a.warmup, a.repeat, env, tmp)
            g = {}
            for fl in GCC_FLAGS:
                g['gcc_' + fl] = gcc_compile_samples(src, os.path.join(tmp, tag), fl,
                                                     a.warmup, a.repeat, env, tmp)
            row = {'qcc': q['t0'], 'qcc_t1': q['t1']}
            for fl in GCC_FLAGS:
                row['gcc_' + fl] = g['gcc_' + fl]
            qmed = q['t0']['median']
            row['ratios'] = {'qcc_over_gcc_O0': round(qmed / g['gcc_O0']['median'], 2)}
            if q['steps']:
                row['qcc_three_stage_steps'] = q['steps']
            b1['sources'][tag] = row
            b2['sources'][tag] = {
                'qcc_t0_wall': q['t0'],
                'qcc_t1_internal_sum': q['t1'],
                'qcc_internal_total': q['internal_total'],
                'phases': q['phases'],
                'tokens_median': q['tokens_median'],
            }
        b1['note'] = 't0 = external wall (subprocess); t1 = QCC_DBG_TIME 合计 (internal, 4 phases)'

        # ---- B4 size（先建稳定产物，亦可给 B3 用 hello）----
        sizes = {}
        for tag, src in (('hello', hello),):
            out_q = build_once(cc_abs, src, os.path.join(tmp, 'sz_q_%s.exe' % tag), a.opt_state, env, tmp)
            sizes['qcc'] = os.path.getsize(out_q)
            for fl in GCC_FLAGS:
                out_g = build_gcc(src, os.path.join(tmp, 'sz_g_%s_%s.exe' % (tag, fl)), fl, env)
                sizes['gcc_' + fl] = os.path.getsize(out_g)
            sizes['ratio_vs_O0'] = round(sizes['qcc'] / sizes['gcc_O0'], 2)
        b4 = sizes

        # ---- B3 runtime（基准集 v2 suite；B3_runtime_ms 保留 loopsum 兼容）----
        default_suite = ['loopsum.c', 'bigbench.c', 'calls.c', 'frames.c', 'bitops.c', 'ptrchain.c']
        if a.rs1_src:
            suite_paths = [os.path.abspath(a.rs1_src)]
        elif a.suite_srcs:
            suite_paths = [os.path.abspath(x.strip()) for x in a.suite_srcs.split(',') if x.strip()]
        else:
            suite_paths = [os.path.join(BENCH, x) for x in default_suite]
        if not suite_paths:
            raise SystemExit('B3 suite 为空')
        suite_progs = {}
        all_equal = True
        for sp in suite_paths:
            if not os.path.exists(sp):
                raise SystemExit('B3 suite 源缺失: %s' % sp)
            pname = os.path.basename(sp)
            exes = {}
            exes['qcc'] = build_once(cc_abs, sp, os.path.join(tmp, 'rt_%s_q.exe' % pname), a.opt_state, env, tmp)
            for fl in GCC_FLAGS:
                exes['gcc_' + fl] = build_gcc(sp, os.path.join(tmp, 'rt_%s_g_%s.exe' % (pname, fl)), fl, env)
            b3p = {'source': pname, 'runs': {}, 'result_equal': False}
            outs = {}
            for k, exe in exes.items():
                st, rc, out = run_samples(exe, a.warmup, a.repeat, env_run)
                b3p['runs'][k] = {'stats': st, 'rc': rc, 'stdout_head': out.strip()[:160]}
                outs[k] = (rc, out.replace('\r\n', '\n').replace('\r', '\n'))
            base = outs['gcc_O0']
            eq = (base[0] == 0 and bool(base[1].strip()) and
                  all(rc == 0 and o == base[1] for rc, o in outs.values()))
            b3p['result_equal'] = bool(eq)
            if not eq:
                all_equal = False
            qm = b3p['runs']['qcc']['stats']['median']
            b3p['ratios'] = {}
            for fl in GCC_FLAGS:
                gm = b3p['runs']['gcc_' + fl]['stats']['median']
                b3p['ratios']['qcc_over_gcc_' + fl] = round(qm / gm, 2) if gm else None
            suite_progs[pname] = b3p
        b3_suite = {'programs': suite_progs, 'n_programs': len(suite_progs),
                    'all_equal': bool(all_equal), 'result_equal': bool(all_equal)}
        legacy_name = 'loopsum.c' if 'loopsum.c' in suite_progs else os.path.basename(suite_paths[0])
        b3 = suite_progs[legacy_name]

        # ---- B5 correctness ----
        b5 = {'result_equal': b3_suite['all_equal'], 'suite_all_equal': b3_suite['all_equal']}
        if a.opt_state == 'off' and not a.skip_anchors:
            ra = os.path.join(ROOT, 'tools', 'semantic_anchors', 'run_anchors.py')
            r = subprocess.run([sys.executable, '-X', 'utf8', ra, '--cc', cc_abs],
                               capture_output=True, env=env_run, timeout=1800)
            txt = ((r.stdout or b'') + (r.stderr or b'')).decode('utf-8', 'replace')
            res = parse_anchors_out(txt)
            b5['semantic_anchors_legacy'] = {
                'rc': r.returncode, 'pass': res.get('pass'), 'fail': res.get('fail'),
                'summary': res.get('summary'), 'tail': res.get('tail'),
            }
            if a.anchors_ir:
                env_ir = clean_env({_QCGEN: 'ir'})
                r2 = subprocess.run([sys.executable, '-X', 'utf8', ra, '--cc', cc_abs],
                                    capture_output=True, env=env_ir, timeout=1800)
                txt2 = ((r2.stdout or b'') + (r2.stderr or b'')).decode('utf-8', 'replace')
                res2 = parse_anchors_out(txt2)
                b5['semantic_anchors_ir'] = {
                    'rc': r2.returncode, 'pass': res2.get('pass'), 'fail': res2.get('fail'),
                    'summary': res2.get('summary'), 'tail': res2.get('tail'),
                }
        elif a.opt_state != 'off':
            b5['semantic_anchors_legacy'] = {
                'status': 'unavailable',
                'note': 'Gate 1.2 (2026-12-20): peep-only 链编译器产物 0/51 (qcc rc=0xC0000005)；'
                        '恢复与修复归 G3；本 bench 的 B3/B4 仍如实出数',
            }
        else:
            b5['semantic_anchors_legacy'] = {'status': 'skipped', 'note': '--skip-anchors'}

        finished = time.time()
        clock_end = datetime.datetime.now().astimezone().isoformat(timespec='seconds')
        n_samples = a.repeat
        ref = {
            'schema': 'jiayan-bench-reference/2',
            'opt_state': a.opt_state,
            'cc_sha256': cc_sha,
            'cc_sha8': cc_sha8,
            'cc_path': cc_abs,
            'gcc_version': gcc_line,
            'gcc_ver_tag': gcc_tag,
            'n_samples': n_samples,
            'warmup': a.warmup,
            'samples_rule': 'first --warmup discarded; --repeat effective samples; median[95%CI bootstrap 2000]',
            'eligible_for_external': bool(n_samples >= 10),
            'argv': list(sys.argv),
            'clock': {'started': clock_start, 'finished': clock_end,
                      'epoch_start': round(started, 3), 'epoch_end': round(finished, 3),
                      'elapsed_s': round(finished - started, 2)},
            'B1_compile_speed_ms': b1,
            'B2_compile_phases_ms': b2,
            'B3_runtime_ms': b3,
            'B3_suite_runtime_ms': b3_suite,
            'B4_hello_bytes': b4,
            'B5_correctness': b5,
        }

        # ---- 输出路径（永不覆盖）----
        if a.json:
            out_path = os.path.abspath(a.json)
            os.makedirs(os.path.dirname(out_path), exist_ok=True)
            if os.path.exists(out_path):
                print('REFUSE_OVERWRITE %s（reference 永不覆盖；换名字或删旧文件由人决定）' % out_path)
                return 2
        else:
            os.makedirs(a.bench_dir, exist_ok=True)
            n = 1
            while True:
                out_path = os.path.join(a.bench_dir, 'reference_%s_%s_%s_%d.json' % (
                    cc_sha8, a.opt_state, gcc_tag, n))
                if not os.path.exists(out_path):
                    break
                n += 1
        with open(out_path, 'x', encoding='utf-8', newline='\n') as f:
            json.dump(ref, f, ensure_ascii=False, indent=2)
            f.write('\n')

        # ---- 摘要 ----
        print('GOLD_BENCH cc=%s opt_state=%s n=%d warmup=%d eligible_for_external=%s'
              % (cc_sha8, a.opt_state, n_samples, a.warmup, ref['eligible_for_external']))
        for tag in ('hello', 'min'):
            r = b1['sources'][tag]
            print('B1 %-5s qcc_t0=%.1fms (t1=%s) gcc_O0=%.1fms gcc_O2=%.1fms gcc_Os=%.1fms ratio_O0=%.2f'
                  % (tag, r['qcc']['median'],
                     (r['qcc_t1']['median'] if r.get('qcc_t1') else '-'),
                     r['gcc_O0']['median'], r['gcc_O2']['median'], r['gcc_Os']['median'],
                     r['ratios']['qcc_over_gcc_O0']))
        for tag in ('hello', 'min'):
            s = b2['sources'][tag]
            ph = s['phases']
            print('B2 %-5s t1=%sms phases=%s' % (
                tag, (s['qcc_t1_internal_sum']['median'] if s.get('qcc_t1_internal_sum') else '-'),
                ','.join('%s=%.0f' % (k, ph[k]['median']) for k in ('词法+宏展开', '解析', '码生成', '对象写') if k in ph)))
        print('B3 loopsum qcc=%.1fms gcc_O0=%.1fms gcc_O2=%.1fms gcc_Os=%.1fms eq=%s'
              % (b3['runs']['qcc']['stats']['median'], b3['runs']['gcc_O0']['stats']['median'],
                 b3['runs']['gcc_O2']['stats']['median'], b3['runs']['gcc_Os']['stats']['median'],
                 b3['result_equal']))
        if len(suite_progs) > 1 or legacy_name != 'loopsum.c':
            for pn, pb in suite_progs.items():
                print('B3 %-11s qcc=%.1fms gcc_O0=%.1fms eq=%s'
                      % (pn, pb['runs']['qcc']['stats']['median'], pb['runs']['gcc_O0']['stats']['median'],
                         pb['result_equal']))
            print('B3 suite n_programs=%d all_equal=%s' % (len(suite_progs), all_equal))
        print('B4 hello_bytes qcc=%d gcc_O0=%d ratio=%.2f' % (b4['qcc'], b4['gcc_O0'], b4['ratio_vs_O0']))
        print('B5 anchors=%s' % json.dumps(b5.get('semantic_anchors_legacy'), ensure_ascii=False)[:220])
        print('JSON %s' % out_path)
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == '__main__':
    sys.exit(main())
