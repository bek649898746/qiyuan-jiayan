# -*- coding: utf-8 -*-
"""check_wp8.py — G2.5 / WP8 三条真缺口判据（2026-12-20 · 虾米）

① 非 ASCII 标识符纳入 A6085 UTF-8 校验（含 中部 BOM 一行豁免；现有字面量负锚仍红）
② line/col 同源（--dj 结构化诊断：loc.line 与 loc.col 取同一 AST 节点 节行表/节列表；col 非 0 且等于词元字节列）
③ 命令行双编码（是中文开关 同时接受 GBK(CP936) 与 UTF-8 字节；英文别名 --selfcheck/--repeat 成立）

用法: python -X utf8 scripts/check_wp8.py --cc qcc_zh_seed.exe
退出: 0 全过；1 有失败
"""
import argparse
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
RT = os.path.join(ROOT, 'srclib', 'qcc_rt.c')
SRC = os.path.join(ROOT, 'srclib_jiayan', 'qcc_zh.jy')
sys.path.insert(0, HERE)
from qcc_codegen import ENV_VAR as _QCGEN  # noqa: E402


def clean_env():
    env = dict(os.environ)
    env['QCC_RT_PATH'] = RT
    for k in list(env):
        if k.startswith('QCC_DBG') or k in ('QCC_DUMP', _QCGEN):
            env.pop(k, None)
    return env


def run(cmd, cwd=None):
    p = subprocess.run(cmd, capture_output=True, env=clean_env(), cwd=cwd, timeout=180)
    return p.returncode, (p.stdout + p.stderr).decode('utf-8', 'replace')


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(ROOT, 'qcc_zh_seed.exe'))
    ap.add_argument('--json', default='')
    a = ap.parse_args(argv)
    cc = os.path.abspath(a.cc)
    if not os.path.exists(cc):
        print('WP8 FAIL: --cc missing %s' % cc)
        return 1
    tmp = tempfile.mkdtemp(prefix='wp8_')
    checks = []
    def rec(name, ok, detail=''):
        checks.append({'name': name, 'ok': bool(ok), 'detail': detail[:300]})
        print('%s %-28s %s' % ('[PASS]' if ok else '[FAIL]', name, detail[:200]))

    try:
        # ①-1 非法 UTF-8 标识符 -> A6085
        p1 = os.path.join(tmp, 'id_bad.c')
        with open(p1, 'wb') as f:
            f.write(b'int main(void) {\n    int \xff\xfeabc = 1;\n    return 0;\n}\n')
        rc, out = run([cc, p1, '-o', os.path.join(tmp, 'id_bad.exe')])
        rec('a6085_bad_identifier', rc != 0 and 'A6085' in out, 'rc=%d %s' % (rc, out.strip().splitlines()[0] if out.strip() else ''))

        # ①-2 合法中文标识符
        p2 = os.path.join(tmp, 'id_ok.c')
        io.open(p2, 'w', encoding='utf-8', newline='\n').write(
            'int main(void) {\n    int \u7532 = 1;\n    return \u7532 - 1;\n}\n')
        rc, out = run([cc, p2, '-o', os.path.join(tmp, 'id_ok.exe')])
        ok2 = (rc == 0)
        if ok2:
            r = subprocess.run([os.path.join(tmp, 'id_ok.exe')], capture_output=True)
            ok2 = (r.returncode == 0)
        rec('a6085_valid_identifier', ok2, 'rc=%d' % rc)

        # ①-3 中部 BOM 豁免（不报 A6085）
        p3 = os.path.join(tmp, 'bom.c')
        with open(p3, 'wb') as f:
            f.write(b'int main(void) {\n\xef\xbb\xbf\n    return 0;\n}\n')
        rc, out = run([cc, p3, '-o', os.path.join(tmp, 'bom.exe')])
        rec('a6085_bom_exempt', 'A6085' not in out, 'rc=%d A6085=%s' % (rc, 'A6085' in out))

        # ①-4 既有负锚仍报 A6085
        negs = [
            os.path.join(ROOT, 'tools', 'err_anchors', 'err_A6085_v1.c'),
            os.path.join(ROOT, 'tools', 'err_anchors', 'err_A6085_v2.c'),
            os.path.join(ROOT, 'scripts', 'feat_zh_utf8269_neg.c'),
        ]
        ok_neg = True
        det = []
        for f in negs:
            rc, out = run([cc, f, '-o', os.path.join(tmp, 'neg.exe')])
            ok = (rc != 0 and 'A6085' in out)
            ok_neg = ok_neg and ok
            det.append('%s:%s' % (os.path.basename(f), 'ok' if ok else 'BAD'))
        rec('a6085_existing_negatives', ok_neg, ' '.join(det))

        # ② line/col 同源（--dj JSON loc.line=3 loc.col=12）
        p4 = os.path.join(tmp, 'diag.c')
        io.open(p4, 'w', encoding='utf-8', newline='\n').write(
            'int main(void) {\n    int x = 1;\n    return y;\n}\n')
        rc, out = run([cc, '--dj', p4, '-o', os.path.join(tmp, 'diag.exe')])
        line = col = None
        try:
            j = json.loads(out[out.find('{'):out.rfind('}') + 1])
            loc = j['diagnostics'][0]['loc']
            line, col = loc.get('line'), loc.get('col')
        except Exception as e:
            det = 'parse-err %s out=%s' % (e, out[:160])
        else:
            det = 'line=%s col=%s' % (line, col)
        rec('diag_line_col_same_source', line == 3 and col == 12, det)

        # ③-1 命令行 --自检 (GBK) 与 --selfcheck 等价识别
        hello = os.path.join(ROOT, 'bench', 'hello.c')
        hout = os.path.join(tmp, 'h.exe')
        rc_zh, out_zh = run([cc, '--\u81ea\u68c0', 'deadbeef', hello, '-o', hout])
        rc_en, out_en = run([cc, '--selfcheck', 'deadbeef', hello, '-o', hout])
        ok_cli = ('SELFCHECK' in out_zh) and ('SELFCHECK' in out_en) and (rc_zh == rc_en)
        rec('cli_zh_selfcheck_gbk', ok_cli, 'zh_rc=%d en_rc=%d zh=%r' % (rc_zh, rc_en, out_zh.strip()[:80]))

        # ③-2 命令行 --重复 (GBK) 与 --repeat 等价
        if os.path.exists(hout):
            os.remove(hout)
        rc_zh, out_zh = run([cc, '--\u91cd\u590d', '1', hello, '-o', hout])
        run_out = ''
        if rc_zh == 0 and os.path.exists(hout):
            run_out = subprocess.run([hout], capture_output=True).stdout.decode('utf-8', 'replace').strip()
        ok_rep = (rc_zh == 0 and run_out == 'hello')
        rec('cli_zh_repeat_gbk', ok_rep, 'rc=%d run=%r' % (rc_zh, run_out))
        if os.path.exists(hout):
            os.remove(hout)
        rc_en, out_en = run([cc, '--repeat', '1', hello, '-o', hout])
        run_out2 = ''
        if rc_en == 0 and os.path.exists(hout):
            run_out2 = subprocess.run([hout], capture_output=True).stdout.decode('utf-8', 'replace').strip()
        rec('cli_en_repeat_alias', rc_en == 0 and run_out2 == 'hello', 'rc=%d run=%r' % (rc_en, run_out2))

        # ③-3 源码级：双编码分支存在 + 英文别名已成立（静态，防回归）
        src_text = io.open(SRC, encoding='utf-8').read()
        ok_src = ('比较字符串(实参, utf8名)' in src_text and
                  '\"--\u81ea\u68c0\"' in src_text and '\"--\u91cd\u590d\"' in src_text and
                  '比较字符串(整劣[参序], \"--selfcheck\")' in src_text and
                  '比较字符串(整劣[参序], \"--repeat\")' in src_text)
        rec('cli_utf8_branch_and_en_alias', ok_src, 'static-source-check')

        failed = [c for c in checks if not c['ok']]
        if a.json:
            io.open(a.json, 'w', encoding='utf-8', newline='\n').write(
                json.dumps({'checks': checks, 'pass': len(checks) - len(failed), 'fail': len(failed)},
                           ensure_ascii=False, indent=2) + '\n')
        if failed:
            print('WP8 FAIL: %d/%d' % (len(failed), len(checks)))
            return 1
        print('WP8 PASS: %d/%d' % (len(checks), len(checks)))
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == '__main__':
    sys.exit(main())
