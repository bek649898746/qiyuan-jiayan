#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""check_expr_bounds.py —— 表达式上下限可复跑探针集（D1577 收口）

覆盖：
  L1–L4 下限：最小 main / hello / 单变量+if+loop / 空文件（注释）
  U1 / R1：长表达式链 `1+1+…+1` 100 / 1000 / 5000 必须在限定时间编译完成（线性化后 ~亚秒~秒级），
           20000 项必须确定性 A5001 资源护栏拒绝（表达式嵌套深度 16384，不静默超时/不崩）
  U4 / R5：长 `&&` / `||` 短路链 1000 项
  R2：深括号 200 层
  R4：长赋值链 `a=a+1;` × 5000
退出码 0 = 全部 PASS。
"""
import argparse, os, subprocess, sys, tempfile, time
from qcc_codegen import ENV_VAR as _QCGEN  # 唯一真源 (qcc_codegen_single_check)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def chain(n):
    return '#包含 <stdio.h>\n函数 整 主(空) { 整 x = ' + '1+' * (n - 1) + '1; 格式化 "%d\\n", x; 返 0; }\n'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(ROOT, 'qcc_zh_seed.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(ROOT, a.cc)
    if not os.path.exists(cc):
        print('[环境] 找不到编译器:', cc)
        return 2
    env = dict(os.environ)
    for k in (_QCGEN, 'QCC_TEST_BIN', 'QCC_SSA', 'QCC_RA', 'QCC_DOM', 'QCC_DUMP'):
        env.pop(k, None)
    env['QCC_RT_PATH'] = os.path.join(ROOT, 'srclib', 'qcc_rt.c')
    tmp = tempfile.mkdtemp(prefix='expr_bounds_', dir=os.environ.get('TEMP'))
    bad = 0

    def run_probe(name, code, mode='ok_or_guard', timeout=30, max_s=None):
        nonlocal bad
        src = os.path.join(tmp, name + '.jy')
        open(src, 'w', encoding='utf-8', newline='\n').write(code)
        t = time.time()
        try:
            p = subprocess.run([cc, src, '-c', '-o', os.path.join(tmp, name + '.o')],
                               env=env, capture_output=True, timeout=timeout)
            el = time.time() - t
            rc = p.returncode
            out = (p.stdout + p.stderr).decode('utf-8', 'replace')
        except subprocess.TimeoutExpired:
            el = time.time() - t
            rc = 124
            out = 'TIMEOUT'
        if mode == 'must_ok':
            ok = (rc == 0)
        elif mode == 'must_guard':
            ok = (rc != 0 and 'A5001' in out and '表达式嵌套深度' in out)
        else:
            ok = (rc == 0) or (rc != 0 and 'A5001' in out)
        if ok and max_s is not None and rc == 0 and el > max_s:
            ok = False
        if not ok:
            bad += 1
        print('%-4s %-24s rc=%-3d %6.2fs %s' % ('PASS' if ok else 'FAIL', name, rc, el,
              out.strip().splitlines()[0][:120] if out.strip() else ''))

    for n in (100, 1000, 5000):
        run_probe('u1_expr%d' % n, chain(n), 'must_ok', timeout=30, max_s=(5.0 if n < 5000 else 10.0))
    run_probe('u1_expr20000_guard', chain(20000), 'must_guard', timeout=30)
    run_probe('l1_min', '函数 整 主(空) { 返 0; }\n', 'must_ok')
    run_probe('l2_hello', '#包含 <stdio.h>\n函数 整 主(空) { 格式化 "hi\\n", 0; 返 0; }\n', 'must_ok')
    run_probe('l3_var_if_loop', '#包含 <stdio.h>\n函数 整 主(空) { 整 x = 0; 若 (1) { x = 1; } 循环 (x < 3) { x = x + 1; } 返 x - 3; }\n', 'must_ok')
    run_probe('l4_empty', '/* only comment */\n', 'must_ok')
    run_probe('u4_and_chain', '#包含 <stdio.h>\n函数 整 主(空) { 整 x = ' + '1&&' * 999 + '1; 返 x - 1; }\n', 'ok_or_guard')
    run_probe('u4_or_chain', '#包含 <stdio.h>\n函数 整 主(空) { 整 x = ' + '0||' * 999 + '0; 返 x; }\n', 'ok_or_guard')
    run_probe('r2_parens200', '#包含 <stdio.h>\n函数 整 主(空) { 整 x = ' + '(' * 200 + '1' + ')' * 200 + '; 返 x - 1; }\n', 'ok_or_guard')
    run_probe('r4_assign_chain', '#包含 <stdio.h>\n函数 整 主(空) { 整 a = 0; ' + 'a=a+1; ' * 5000 + '返 a - 5000; }\n', 'ok_or_guard')
    run_probe('u4_ternary200', '#包含 <stdio.h>\n函数 整 主(空) { 整 x = ' + '1?1:' * 200 + '0; 返 x - 1; }\n', 'ok_or_guard')
    print('== 表达式上下限探针集: %s ==' % ('PASS' if bad == 0 else 'FAIL %d' % bad))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
