#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""check_ir_gfloat_cmp —— 全局/静态 float 标量 作 比较操作数（IR 路）判据（包 C · 2026-12-30 虾米）。

来路：`ci_zh_feat` 红锚 R7 `feat_zh_file_scope_typedef_float_ok.c`（`文单标=7.500000 (应 7.5)`）。
本轮 缩到 2 行最小复现：`float v = 7.5f; int main(void){ return (v == 7.5f) ? 0 : 4; }`
  —— 默认/-O1/-O2 返回 4（错）· -O0 返回 0（对）；值本身对（v*1000==7500、v>1.0f 真）。
  根因（本轮锁）：链接模式（-o）二次 codegen ⟹ 发抽象 的 `(旧高 / 256) * 256` 在 现高 为负（bit15 浮点标
  已置）时 不保 高字节（有符号除法 截断）＋ `现高 += 32768` 不幂等（二次登记 16 位回绕 ⟹ bit15 丢）
  ⟹ IR 抽载回放 见 bit15=0 走 静态整数载入（mov eax,[v]） 而非 载单静 ⟹ 比较 错。

断言（C1..C7）：
  C1 最小复现 默认档 rc==0（修前 4）
  C2 同源 -O0 rc==0（对照：legacy 路 本就对）
  C3 值路径：t=v 比较 ==7.5f 且 (int)(v*1000.0f)==7500 → rc==0
  C4 对照形态 不被改坏：局部 float / 全局数组元素 / 指针解引用 比较 → 各 rc==0
  C5 六比较符：== != < > <= >= 于 static float 7.5f 全对 → rc==0
  C6 最小复现 -O2 档 rc==0
  C7 原锚 `scripts/feat_zh_file_scope_typedef_float_ok.c` 编+跑 → stdout 含 PASS 且 rc==0

用法: python -X utf8 scripts/check_ir_gfloat_cmp.py [--cc qcc_zh_seed.exe]
退出码: 0 = PASS / 1 = RED / 2 = 环境缺
"""
import argparse
import os
import shutil
import subprocess
import sys
import tempfile

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

MIN = 'float v = 7.5f;\nint main(void){ return (v == 7.5f) ? 0 : 4; }\n'
VAL = 'float v = 7.5f;\nint main(void){ float t = v; if (t != 7.5f) return 9; if ((int)(v * 1000.0f) != 7500) return 8; return 0; }\n'
SIXOP = ('static float v = 7.5f;\n'
         'int main(void){ if (!(v == 7.5f)) return 1; if (v != 7.5f) return 2; if (v < 7.5f) return 3;\n'
         ' if (v > 7.5f) return 4; if (!(v <= 7.5f)) return 5; if (!(v >= 7.5f)) return 6; return 0; }\n')
LOC = 'int main(void){ float v = 7.5f; return (v == 7.5f) ? 0 : 4; }\n'
ARR = 'float a[2] = {7.5f, 1.0f};\nint main(void){ return (a[0] == 7.5f) ? 0 : 4; }\n'
PTR = 'float v = 7.5f; float *p = &v;\nint main(void){ return (*p == 7.5f) ? 0 : 4; }\n'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(REPO, 'qcc_zh_seed.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(REPO, a.cc)
    rt = os.path.join(REPO, 'srclib', 'qcc_rt.c')
    if not os.path.exists(cc):
        print('[环境] 编译器不存在: %s' % cc)
        return 2
    env = dict(os.environ)
    env['QCC_RT_PATH'] = rt
    for k in list(env):
        if k.startswith('QCC_DBG') or k in ('QCC_CODEGEN', 'QCC_DUMP', 'QCC_MID_OFF', 'QCC_IR_STATS'):
            env.pop(k, None)
    wd = tempfile.mkdtemp(prefix='_gfltcmp_')
    fails = []

    def build_run(tag, src_txt, flags=None):
        sp = os.path.join(wd, tag + '.c')
        ep = os.path.join(wd, tag + '.exe')
        open(sp, 'w', encoding='ascii', newline='\n').write(src_txt)
        try:
            r = subprocess.run([cc] + (flags or []) + [sp, '-o', ep], cwd=REPO, env=env,
                               capture_output=True, timeout=90)
        except subprocess.TimeoutExpired:
            return 99, b'', b'TIMEOUT'
        out = b''
        rc = None
        if r.returncode == 0 and os.path.exists(ep):
            rr = subprocess.run([ep], cwd=wd, capture_output=True, timeout=30)
            rc = rr.returncode
            out = rr.stdout or b''
        return r.returncode, rc, (r.stderr or b'') + out

    try:
        for tag, txt, flags, want_rc in (
                ('C1', MIN, [], 0), ('C2', MIN, ['-O0'], 0), ('C3', VAL, [], 0),
                ('C4a_loc', LOC, [], 0), ('C4b_arr', ARR, [], 0), ('C4c_ptr', PTR, [], 0),
                ('C5', SIXOP, [], 0), ('C6', MIN, ['-O2'], 0)):
            crc, rrc, msg = build_run(tag, txt, flags)
            ok = (crc == 0 and rrc == want_rc)
            print('%-3s %-8s compile=%d run_rc=%s (期望 0)  %s' % ('[OK]' if ok else '[FAIL]', tag, crc, rrc,
                                                                  msg.decode('utf-8', 'replace')[:80]))
            if not ok:
                fails.append('%s compile=%d run=%s' % (tag, crc, rrc))
        # C7 原锚
        anc = os.path.join(REPO, 'scripts', 'feat_zh_file_scope_typedef_float_ok.c')
        ep = os.path.join(wd, 'anchor.exe')
        r = subprocess.run([cc, anc, '-o', ep], cwd=REPO, env=env, capture_output=True, timeout=90)
        out = b''
        rrc = None
        if r.returncode == 0 and os.path.exists(ep):
            rr = subprocess.run([ep], cwd=wd, capture_output=True, timeout=30)
            rrc = rr.returncode
            out = rr.stdout or b''
        ok = (r.returncode == 0 and rrc == 0 and b'PASS' in out)
        print('%-3s %-8s compile=%d run_rc=%s out=%r' % ('[OK]' if ok else '[FAIL]', 'C7', r.returncode, rrc, out[:60]))
        if not ok:
            fails.append('C7 anchor compile=%d run=%s out=%r' % (r.returncode, rrc, out[:60]))
    finally:
        shutil.rmtree(wd, ignore_errors=True)
    if fails:
        print('[FAIL] 全局/静态 float 标量 比较 判据 不闭合: %s' % '; '.join(fails))
        return 1
    print('[PASS] 全局/静态 float 标量 比较（C1..C7）: 最小复现 默认/-O2 rc=0 · -O0 对 · 值对 · 局部/数组/指针 对照对 · 六比较符对 · 原锚 PASS')
    return 0


if __name__ == '__main__':
    sys.exit(main())
