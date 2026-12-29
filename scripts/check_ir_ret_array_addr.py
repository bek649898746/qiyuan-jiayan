#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""check_ir_ret_array_addr.py —— IR 「64 位值长读」消费块 对 数组名退化（值表退）先发地址（R7 RETARRAY）

背景（2026-12-23 虾米 · R7 根治）：
  `IR值长读` 是「值引用直发一次性 64 位读请求」，消费块（`若 (节 >= 值基)` 分支）原本：
    值表存==2 → 中发(满丁)（取静64 = mov rip）
    值表存==1 → 移寄存器帧64（mov）
  但 **数组名退化（值表退=1）** 的「读」= 取地址（lea）：
    · `return (void*)静态数组`（抽返 设点：节长标[子0]=1 && 源>=值基 ⟹ IR值长读=1）⟹ 原发
      `mov 0x0(%rip),%rax` 把数组首 8 字节当指针返回（**真错码**；sqlite3_errmsg16 2 处）。
  修：消费块先判 值表退 → 静态 缺捌(lea rip) / 帧 取帧址(lea rbp)（并 节长标=1 地址恒 64 位）。
  sqlite 套定向：sqlite3.c legacy/IR 由 DIFF 转 SAME（af77d3d23ae9）。

判据（全部通过才 PASS）：
  S1 静态防回退：主源 IR值长读 消费块内含 值表退 地址分支
  B1..B5 最小载体 legacy vs IR `-c` 产物逐字节相同：
        sqlite errmsg16 复刻 / 帧数组 cast / 静态 char 数组 / 静态 int 取址 / long 返回 int（回归）
  R1 运行语义：`pick(0)/pick(1)` 返回静态 u16 数组地址，运行 rc=0（IR 错码时非 0/崩）
  F1 `check_ir_owns_codegen.py` 16 条全绿 · F2 `check_ir_forms.py` 25/25 形态族逐字节一致

用法：python scripts\\check_ir_ret_array_addr.py [--cc qcc_zh_v2.exe]
退出码：0 = PASS；1 = FAIL；2 = 环境未就绪
"""
from qcc_codegen import ENV_VAR as _QCGEN
import argparse
import hashlib
import os
import subprocess
import sys
import tempfile

sys.stdout.reconfigure(encoding='utf-8', errors='replace')

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAIN = os.path.join(ROOT, 'srclib_jiayan', 'qcc_zh.jy')

CASES = [
    ('B1_sqlite_errmsg16', r'''typedef unsigned short u16;
const void *pick(int db){
  static const u16 outOfMem[] = {'o','u','t',' ',0};
  static const u16 misuse[] = {'b','a','d',0};
  const void *z;
  if( !db ){ return (void *)outOfMem; }
  if( db == 1 ){ return (void *)misuse; }
  z = 0;
  return z;
}
'''),
    ('B2_frame_arr_cast', r'''typedef unsigned short u16;
const void *f(void){ u16 a[4]; a[0]=1; return (void*)a; }
'''),
    ('B3_static_char_arr', r'''const char *f(void){ static const char s[]="abc"; return s; }
'''),
    ('B4_static_int_addr', r'''static int g=5;
const void *f(void){ return (void*)&g; }
'''),
    ('B5_long_ret_int', r'''long f(int x){ return x; }
long h(int x){ long y = x; return y; }
'''),
]

RUN_SRC = r'''typedef unsigned short u16;
const void *pick(int c){
  static const u16 a[] = {'o','u','t',0};
  static const u16 b[] = {'b','a','d',0};
  if( c == 0 ){ return (void *)a; }
  return (void *)b;
}
int main(void){ const u16 *p = (const u16*)pick(0); const u16 *q = (const u16*)pick(1);
  return (p[0]=='o' && p[2]=='t' && q[0]=='b' && q[2]=='d') ? 0 : 1; }
'''


def sha(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def run_cc(exe, args, env_extra=None):
    env = dict(os.environ)
    env[_QCGEN] = 'legacy'
    if env_extra:
        env.update(env_extra)
    rt = os.path.join(ROOT, 'srclib', 'qcc_rt.c')
    if os.path.exists(rt):
        env['QCC_RT_PATH'] = rt
    p = subprocess.run([exe] + args, capture_output=True, text=True,
                       encoding='utf-8', errors='replace', env=env)
    return p.returncode, (p.stdout or '') + (p.stderr or '')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(ROOT, 'qcc_zh_v2.exe'))
    a = ap.parse_args()
    exe = a.cc if os.path.isabs(a.cc) else os.path.join(ROOT, a.cc)
    if not os.path.exists(exe):
        print(f'[环境] 找不到编译器: {exe}')
        return 2
    if not os.path.exists(MAIN):
        print(f'[环境] 找不到主源: {MAIN}')
        return 2

    bad = 0
    print('=' * 74)
    print('  IR 64 位值长读 · 数组名退化先发地址判据（R7 RETARRAY）')
    print(f'  编译器: {exe}')
    print('=' * 74)

    src = open(MAIN, encoding='utf-8').read()
    ok_s = ('若 (IR值长读 != 0 && 值位 >= 0 && 值位 < 值总容)' in src
            and '若 (值表退[值位]) {' in src
            and src.find('若 (值表退[值位]) {') < src.find('若 (值表存[值位] == 2) { 中发(满丁, 值表偏[值位], 1, 0); 中刷(); 节长标[节] = 1; 返; }')
            )
    if not ok_s:
        bad += 1
    print('%-4s %-24s %s' % ('PASS' if ok_s else 'FAIL', 'S1_值表退先行',
                             'IR值长读 消费块先判 值表退' if ok_s else '未找到 值表退 地址分支'))

    tmp = tempfile.mkdtemp(prefix='irretarr_', dir=os.environ.get('TEMP'))
    for name, body in CASES:
        p = os.path.join(tmp, name + '.c')
        with open(p, 'w', encoding='utf-8', newline='\n') as f:
            f.write(body)
        lo = os.path.join(tmp, name + '.lg.o')
        io_ = os.path.join(tmp, name + '.ir.o')
        r1, o1 = run_cc(exe, [p, '-c', '-o', lo])
        r2, o2 = run_cc(exe, [p, '-c', '-o', io_], {_QCGEN: 'ir'})
        if r1 != 0 or r2 != 0:
            bad += 1
            print('FAIL %-24s 编译失败 lg=%d ir=%d  %s' % (name, r1, r2, (o2 or o1)[:120]))
            continue
        h1, h2 = sha(lo), sha(io_)
        ok = h1 == h2
        if not ok:
            bad += 1
        print('%-4s %-24s LG=%s IR=%s' % ('PASS' if ok else 'FAIL', name, h1[:12], h2[:12]))

    # R1 运行语义（legacy / IR 两路各编译运行）
    p = os.path.join(tmp, 'run_case.c')
    with open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(RUN_SRC)
    run_ok = True
    for mode, ex in (('legacy', None), ('ir', {_QCGEN: 'ir'})):
        exe_r = os.path.join(tmp, 'run_%s.exe' % mode)
        rc, txt = run_cc(exe, [p, '-o', exe_r], ex)
        if rc != 0:
            run_ok = False
            print('FAIL R1_%s 编译 rc=%d %s' % (mode, rc, txt[:120]))
            break
        rr = subprocess.run([exe_r], capture_output=True)
        if rr.returncode != 0:
            run_ok = False
            print('FAIL R1_%s 运行 rc=%d' % (mode, rr.returncode))
    if not run_ok:
        bad += 1
    else:
        print('%-4s %-24s legacy/IR 两路运行 rc=0（返回静态数组地址正确）' % ('PASS', 'R1_运行语义'))

    for tag, sname, needle in (('F1_owns', 'check_ir_owns_codegen.py', 'IR 十六条判据全绿'),
                               ('F2_forms', 'check_ir_forms.py', '形态族：25/25 通过')):
        cp = os.path.join(ROOT, 'scripts', sname)
        r = subprocess.run([sys.executable, '-X', 'utf8', cp, '--cc', exe],
                           capture_output=True, text=True, encoding='utf-8', errors='replace')
        out = (r.stdout or '') + (r.stderr or '')
        ok = (r.returncode == 0 and needle in out)
        if not ok:
            bad += 1
        print('%-4s %-24s %s' % ('PASS' if ok else 'FAIL', tag,
                                 needle if ok else ('%s rc=%d' % (sname, r.returncode))))

    print()
    if bad == 0:
        print('[通过 PASS] IR 值长读·数组名退化地址判据全绿（S1/B1..B5/R1/F1/F2）')
        return 0
    print(f'[FAIL] 失败 {bad} 项')
    return 1


if __name__ == '__main__':
    sys.exit(main())
