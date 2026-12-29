# -*- coding: utf-8 -*-
"""M-0 fail-closed 回归判据 (2026-12-25 虾米).

覆盖:
  1) 编译器主源 srclib_jiayan/qcc_zh.jy 走 -c 与 -o 两条路径: 均 rc=0 / 打印 OK: / 无 A1001「生成栈深」/ 产物存在.
  2) 必错输入 (未声明读/未声明写/R707 引用早于声明/缺初始化表达式 —— 含 **文件作用域** `int x = ;`
     与 `int a = 1, b = ;` [A-3 2026-12-26]) 在 -c 与 -o 下:
     rc != 0, stderr 含 [ERR] A<码>, stdout 不含 OK:, 且不落产物 (fail-closed; 原 假绿: 错误后仍打 OK+落产物).
  3) 正例对照 (int x = 1; -c / 带 main 的 -c、-o): rc=0 + OK: + 产物存在 (不得误拒合法声明).
用法: python -X utf8 scripts/check_m0_fail_closed.py --cc qcc_zh_seed.exe
"""
import argparse, os, subprocess, sys, tempfile
from qcc_codegen import ENV_VAR as _QCGEN  # 唯一真源 (qcc_codegen_single_check)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# (name, src, modes): -o 模式对「引用早于声明」支持前向宽预登记 (合法: 绑定全局实体), 不报错;
#   -c 单遍无预登记 ⟹ R707 响亮 A1001 (预期失败). 故 fwd_global_read 只对 -c 断言 fail-closed.
BAD_CASES = [
    ('undef_read', 'int f(void){ return qzx_undef_read; }\nint main(void){ return f(); }\n', ('-c', '-o')),
    ('undef_write', 'void f(void){ qzx_undef_write = 1; }\nint main(void){ f(); return 0; }\n', ('-c', '-o')),
    ('fwd_global_read', 'int f(void){ return qzx_fwd_g; }\nint qzx_fwd_g = 7;\nint main(void){ return f(); }\n', ('-c',)),
    ('miss_init_expr', 'int main(void){ int x = ; return 0; }\n', ('-c', '-o')),
    # A-3 (2026-12-26 虾米): 文件作用域（无函数）声明缺初始化表达式 —— 原全局声明兜底没接 初值必在() ⟹ -c 静默 rc=0+OK+落 0 码 .o
    ('miss_init_file', 'int x = ;\n', ('-c', '-o')),
    ('miss_init_file_comma', 'int a = 1, b = ;\n', ('-c', '-o')),
    ('miss_semi', 'int main(void){ int x = 1 return x; }\n', ('-c', '-o')),
]

# A-3 正例对照: fail-closed 修复不得误拒合法声明（`int x = 1;` -c 产 .o；带 main 的 -c/-o 均 rc=0+产物）
GOOD_CASES = [
    ('ok_file_decl', 'int x = 1;\n', ('-c',)),
    ('ok_file_main', 'int x = 1;\nint main(void){ return x - 1; }\n', ('-c', '-o')),
]


def run(cc, args, cwd):
    env = dict(os.environ)
    env['QCC_RT_PATH'] = os.path.join(ROOT, 'srclib', 'qcc_rt.c')
    env.pop(_QCGEN, None)
    p = subprocess.run([cc] + args, cwd=cwd, capture_output=True, env=env, timeout=600)
    so = (p.stdout or b'').decode('utf-8', 'replace')
    se = (p.stderr or b'').decode('utf-8', 'replace')
    return p.returncode, so, se


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(ROOT, 'qcc_zh_seed.exe'))
    ap.add_argument('--skip-main', action='store_true', help='跳过主源 -c/-o (慢, 约 2x80s)')
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(ROOT, a.cc)
    tmp = tempfile.mkdtemp(prefix='qcc_m0_')
    fails = []

    if not a.skip_main:
        main_src = os.path.join(ROOT, 'srclib_jiayan', 'qcc_zh.jy')
        for mode, ext in (('-c', '.o'), ('-o', '.exe')):
            out = os.path.join(tmp, 'm0_main' + ext)
            rc, so, se = run(cc, [main_src, mode, '-o', out] if mode == '-c' else [main_src, '-o', out], ROOT)
            ok = (rc == 0 and 'OK:' in so and 'A1001' not in se and '生成栈深' not in se and os.path.exists(out))
            print('[%s] main %s rc=%d OK=%s A1001=%s art=%s' % ('PASS' if ok else 'FAIL', mode, rc, 'OK:' in so, 'A1001' in se, os.path.exists(out)))
            if not ok:
                fails.append('main ' + mode)

    for name, src, modes in BAD_CASES:
        p = os.path.join(tmp, name + '.c')
        open(p, 'w', encoding='utf-8').write(src)
        for mode, ext in [(m, '.o' if m == '-c' else '.exe') for m in modes]:
            out = os.path.join(tmp, name + ext)
            if os.path.exists(out):
                os.remove(out)
            rc, so, se = run(cc, [p] + (['-c'] if mode == '-c' else []) + ['-o', out], ROOT)
            ok = (rc != 0 and ('[ERR] A' in se) and ('OK:' not in so) and (not os.path.exists(out)))
            print('[%s] bad %-16s %s rc=%d OK=%s ERR=%s art=%s' % ('PASS' if ok else 'FAIL', name, mode, rc, 'OK:' in so, '[ERR] A' in se, os.path.exists(out)))
            if not ok:
                fails.append('bad %s %s' % (name, mode))

    for name, src, modes in GOOD_CASES:
        p = os.path.join(tmp, name + '.c')
        open(p, 'w', encoding='utf-8').write(src)
        for mode, ext in [(m, '.o' if m == '-c' else '.exe') for m in modes]:
            out = os.path.join(tmp, name + ext)
            if os.path.exists(out):
                os.remove(out)
            rc, so, se = run(cc, [p] + (['-c'] if mode == '-c' else []) + ['-o', out], ROOT)
            ok = (rc == 0 and ('OK:' in so) and os.path.exists(out))
            print('[%s] good %-15s %s rc=%d OK=%s art=%s' % ('PASS' if ok else 'FAIL', name, mode, rc, 'OK:' in so, os.path.exists(out)))
            if not ok:
                fails.append('good %s %s' % (name, mode))

    print('--- 汇总: %s (失败 %d) ---' % ('PASS' if not fails else 'FAIL', len(fails)))
    if fails:
        print('失败项: ' + ', '.join(fails))
    return 0 if not fails else 1


if __name__ == '__main__':
    sys.exit(main())
