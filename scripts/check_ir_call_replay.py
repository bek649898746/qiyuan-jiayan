#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""check_ir_call_replay.py —— IR 调用/返回回放接管判据（抽调/抽返 T4 解除 + IR值长读 不泄漏）

背景（2026-12-23 虾米 · R4-CALLREPLAY 根治）：
  * `抽调` / `抽返` 顶层原各有 T4 回退（`旧路重跑(节)`）⟹ IR 调用/返回 并未真接管
    （`check_ir_owns_codegen` F3/F4 判红）。解除两处回退后暴露出 `IR值长读` 的跨子树泄漏：
    该标志是「值引用直发（节 >= 值基）一次性 64 位读请求」（消费点 L18599/18603），
    而 `抽存` 帧/静态两支对 **AST 源节点**（< 缓集）按 `节长标[源]` 置 1 ⟹ 传播进子树里
    第一个值引用：
      · cast 包裹的调用里数组实参：legacy `lea` / IR 读成 64 位 `mov`（11 处 lua 指令差）
      · 静态目标 = 调用 且 实参是 int 值引用：legacy 32 位读 / IR 读成 64 位 `mov` + `movsxd`
        （git diffcore-order.c `prepare_order` 1 处）
    修：删去两处对 AST 源节点的 `IR值长读 = 1` 设定（AST 源发射自身按节点宽处理），
    不动 `抽返` 的「值引用直发」设定（`源 >= 值基` 分支，直接消费、不泄漏）。

判据（全部通过才 PASS）：
  S1 静态防回退：主源不再含 `T4: 调回退 legacy 同源` / `T4: 返回退 legacy 同源` 两条回退行
  S2 静态防回退：主源不再含两处 AST 源误设 `节长标[...]) IR值长读 = 1` 旧式
  B1..B4 最小载体 legacy vs IR `-c` 产物逐字节相同（SHA256）
  F 真接管：`check_ir_owns_codegen.py --cc <cc>` 全绿且 F3/F4 为 PASS

用法：python scripts\\check_ir_call_replay.py [--cc qcc_zh_v2.exe]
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
    ('A_cast_call_array_arg', '''int g3(char *s, double *r, int m);
int f(double *result) { const char *e = 0; if (e == 0) { char buff[8]; e = (const char *)g3(buff, result, 1); } return e != 0; }
'''),
    ('B_cast_arg', '''int g3(char *s, double *r, int m);
int f(double *result) { const char *e = 0; if (e == 0) { char buff[8]; e = (const char *)g3((char *)buff, result, 1); } return e != 0; }
'''),
    ('C_static_store_call_int_arg', '''static void *g;
static void *h(int n);
void f(int c) { g = h(c); }
'''),
    ('D_frame_store_call_int_arg', '''void *h(int n);
void *f(int c) { void *p; p = h(c); return p; }
'''),
]


def sha(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def compile_one(exe, src, out, ir):
    env = dict(os.environ)
    if ir:
        env[_QCGEN] = 'ir'
    else:
        env[_QCGEN] = 'legacy'
    rt = os.path.join(ROOT, 'srclib', 'qcc_rt.c')
    if os.path.exists(rt):
        env['QCC_RT_PATH'] = rt
    p = subprocess.run([exe, src, '-c', '-o', out], capture_output=True, text=True,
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
    print('  IR 调用/返回回放接管判据（抽调/抽返 T4 解除 + IR值长读 不泄漏）')
    print(f'  编译器: {exe}')
    print('=' * 74)

    src = open(MAIN, encoding='utf-8').read()
    for tag, pat in (('S1-调回退', '/* T4: 调回退 legacy 同源 */'),
                     ('S1-返回退', '/* T4: 返回退 legacy 同源 */'),
                     ('S2-帧存误设', '节长标[源S5]) IR值长读 = 1'),
                     ('S2-静态存误设', '节长标[子链[存子S].首利一]) IR值长读 = 1')):
        ok = pat not in src
        if not ok:
            bad += 1
        print('%-4s %-14s %s' % ('PASS' if ok else 'FAIL', tag,
                                 '已解除/无旧式' if ok else ('仍存在: ' + pat)))

    tmp = tempfile.mkdtemp(prefix='ircall_', dir=os.environ.get('TEMP'))
    for name, body in CASES:
        p = os.path.join(tmp, name + '.c')
        with open(p, 'w', encoding='utf-8', newline='\n') as f:
            f.write(body)
        lo = os.path.join(tmp, name + '.lg.o')
        io_ = os.path.join(tmp, name + '.ir.o')
        r1, o1 = compile_one(exe, p, lo, False)
        r2, o2 = compile_one(exe, p, io_, True)
        if r1 != 0 or r2 != 0:
            bad += 1
            print('FAIL %-28s 编译失败 lg=%d ir=%d  %s' % (name, r1, r2, (o2 or o1)[:120]))
            continue
        h1, h2 = sha(lo), sha(io_)
        ok = h1 == h2
        if not ok:
            bad += 1
        print('%-4s %-28s LG=%s IR=%s' % ('PASS' if ok else 'FAIL', name, h1[:12], h2[:12]))

    cp = os.path.join(ROOT, 'scripts', 'check_ir_owns_codegen.py')
    r = subprocess.run([sys.executable, '-X', 'utf8', cp, '--cc', exe],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    out = (r.stdout or '') + (r.stderr or '')
    ok_f = (r.returncode == 0
            and 'F3 真接管·实参等量: PASS' in out
            and 'F4 真接管·控制流等量: PASS' in out
            and 'IR 十六条判据全绿' in out)
    if not ok_f:
        bad += 1
    print('%-4s %-28s %s' % ('PASS' if ok_f else 'FAIL', 'F_owns_codegen_F3F4',
                             '抽调/抽返 真接管（F3/F4 PASS + 16 条全绿）' if ok_f
                             else ('check_ir_owns_codegen rc=%d' % r.returncode)))

    print()
    if bad == 0:
        print('[通过 PASS] IR 调用/返回回放接管判据全绿（S1/S2/B1..B4/F）')
        return 0
    print(f'[FAIL] 失败 {bad} 项')
    return 1


if __name__ == '__main__':
    sys.exit(main())
