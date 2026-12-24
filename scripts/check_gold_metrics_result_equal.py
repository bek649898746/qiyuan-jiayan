# -*- coding: utf-8 -*-
"""check_gold_metrics_result_equal.py — G0.2 判据（可复跑）.

问题: tools/gold_metrics.py 的 RS1 `result_equal` 曾只比 stdout, 而 bench/loopsum.c
不打印任何内容 ⟹ 两个空字符串恒等 (恒真), 无法发现「跑失败/输出不同」。

本判据驱动**真实 shipped 路径**:
  A) 用默认 bench/loopsum.c 跑 tools/gold_metrics.py, 断言 JSON
     RS1_loopsum_ms.result_equal == True 且三者 rc==0 且 stdout 非空一致;
  B) 用临时源 `int main(void){return 1;}` (反证: 把 loopsum 改成 exit 1) 再跑,
     断言 result_equal == False (rc!=0 必须破坏相等性)。

用法: python -X utf8 scripts/check_gold_metrics_result_equal.py
"""
import io
import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GOLD = os.path.join(ROOT, 'tools', 'gold_metrics.py')
QCC = os.path.join(ROOT, 'qcc_zh_v1.exe')


def run_gold(json_path, extra=None):
    cmd = [sys.executable, '-X', 'utf8', GOLD, '--cc', QCC, '--repeat', '1',
           '--json', json_path] + (extra or [])
    r = subprocess.run(cmd, cwd=ROOT, capture_output=True)
    out = (r.stdout + r.stderr).decode('utf-8', 'replace')
    if r.returncode != 0:
        raise RuntimeError('gold_metrics rc=%d\n%s' % (r.returncode, out[-1000:]))
    return json.load(io.open(json_path, encoding='utf-8'))


def main():
    if not os.path.exists(QCC):
        print('FAIL: missing compiler %s' % QCC)
        return 1
    tmp = tempfile.mkdtemp(prefix='chk_gold_eq_')
    bad = []
    # A) 正例：真实 bench/loopsum.c
    jp = os.path.join(tmp, 'pos.json')
    d = run_gold(jp)
    rs = d.get('RS1_loopsum_ms', {})
    if rs.get('result_equal') is not True:
        bad.append('positive: result_equal != True (%r)' % (rs.get('result_equal'),))
    if not (rs.get('qcc_rc') == rs.get('gcc_O0_rc') == rs.get('gcc_O2_rc') == 0):
        bad.append('positive: rc not all 0: %r/%r/%r' % (rs.get('qcc_rc'), rs.get('gcc_O0_rc'), rs.get('gcc_O2_rc')))
    if not rs.get('qcc_stdout'):
        bad.append('positive: qcc_stdout empty')
    # B) 反证：退出码 1 的源
    neg_src = os.path.join(tmp, 'loopsum_exit1.c')
    io.open(neg_src, 'w', encoding='utf-8', newline='\n').write('int main(void) { return 1; }\n')
    d2 = run_gold(os.path.join(tmp, 'neg.json'), ['--rs1-src', neg_src])
    rs2 = d2.get('RS1_loopsum_ms', {})
    if rs2.get('result_equal') is not False:
        bad.append('negative(exit1): result_equal != False (%r)' % (rs2.get('result_equal'),))
    if bad:
        for b in bad:
            print('FAIL:', b)
        return 1
    print('GOLD_METRICS_RESULT_EQUAL PASS: positive result_equal=True stdout=%r; negative(exit1) result_equal=False'
          % (rs.get('qcc_stdout'),))
    return 0


if __name__ == '__main__':
    sys.exit(main())
