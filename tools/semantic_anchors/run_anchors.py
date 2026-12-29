# -*- coding: utf-8 -*-
"""语义锚 runner —— gcc 运行输出 == qcc 运行输出

判据只有一条：同一个 .c，gcc -O0 跑出的输出 与 qcc 跑出的输出 **逐字符相同**。
期望值不写死在锚里，每次现场用 gcc 生成基线 ⟹ 锚永不过期。

用法:
  python tools\\semantic_anchors\\run_anchors.py                 跑全部
  python tools\\semantic_anchors\\run_anchors.py --list          只列锚
  python tools\\semantic_anchors\\run_anchors.py 01_xxx          只跑一个（前缀匹配）
  python tools\\semantic_anchors\\run_anchors.py --cc qcc_zh_seed.exe
  python tools\\semantic_anchors\\run_anchors.py --cc qcc_zh_seed.exe --codegen ir   显式 IR 后端（只作用于 qcc 子进程）
  python tools\\semantic_anchors\\run_anchors.py --keep          保留产物

退出码: 0=全 PASS / 1=有 FAIL 或 COMPILE-FAIL / 2=锚自身有问题(ANCHOR-BAD)
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))          # => qiyuan-jiayan
ANCHOR_DIR = os.path.join(HERE, 'anchors')
DEFAULT_CC = 'qcc_zh_v2.exe'
OUT_ROOT = os.environ.get('SEMANTIC_ANCHORS_OUT') or os.path.join(tempfile.gettempdir(), 'qiyuan_semantic_anchors')


def run(cmd, cwd=None, timeout=180, env=None):
    try:
        r = subprocess.run(cmd, cwd=cwd, capture_output=True, timeout=timeout, env=env)
        return r.returncode, r.stdout or b'', r.stderr or b''
    except subprocess.TimeoutExpired:
        return -9, b'', b'TIMEOUT'


def _qcc_env(codegen):
    """--codegen 显式指定 qcc 子进程后端（default=不覆写继承环境；legacy/ir=设 QCC_CODEGEN）。"""
    if not codegen or codegen == 'default':
        return None
    e = dict(os.environ)
    e['QCC_CODEGEN'] = codegen
    return e


def list_anchors():
    if not os.path.isdir(ANCHOR_DIR):
        return []
    return sorted(f[:-2] for f in os.listdir(ANCHOR_DIR) if f.endswith('.c'))


def _brief(b, n=140):
    s = b.decode('utf-8', 'replace').replace('\r', ' ').replace('\n', ' ')
    s = re.sub(r'\s+', ' ', s).strip()
    return s[:n]


def _norm(b):
    """换行归一化 —— 比较前必做。

    实测（2026-12-11）：同一份锚，gcc 在 Windows 文本模式发 CRLF（44 字节），
    qcc 内建 printf 发 LF（40 字节）⟹ 逐字节比会全部假 FAIL。
    这是 **printf 实现差异**，不是代码生成差异，必须归一化后再比。
    """
    s = b.decode('utf-8', 'replace')
    return s.replace('\r\n', '\n').replace('\r', '\n')


def one(name, cc_path, outdir, codegen=None, flags=None):
    """返回 (状态, 锚名, 说明)"""
    src = os.path.join(ANCHOR_DIR, name + '.c')
    if not os.path.exists(src):
        return 'SKIP', name, '源不存在'
    stem = os.path.join(outdir, name)

    # ---- ① gcc 基线 ----
    gc = stem + '.gcc.exe'
    rc, so, se = run(['gcc', '-O0', '-w', '-o', gc, src])
    if rc != 0 or not os.path.exists(gc):
        return 'ANCHOR-BAD', name, 'gcc 编不过: ' + _brief(se)
    rc, og, se = run([gc])
    if rc != 0:
        return 'ANCHOR-BAD', name, 'gcc 产物运行 rc=%d %s' % (rc, _brief(se))

    # ---- ② qcc ----
    qe = stem + '.qcc.exe'
    if os.path.exists(qe):
        os.remove(qe)
    rc2, so2, se2 = run([cc_path, src, '-o', qe] + list(flags or []), cwd=ROOT, env=_qcc_env(codegen))
    if rc2 != 0:
        return 'COMPILE-FAIL', name, 'qcc rc=%d %s' % (rc2, _brief(se2))
    if not os.path.exists(qe):
        return 'COMPILE-FAIL', name, 'qcc 未产出 exe（rc=0 但无文件）'

    rc3, oq, se3 = run([qe])
    if rc3 != 0:
        return 'RUN-CRASH', name, 'qcc 产物运行 rc=%d %s' % (rc3, _brief(se3))

    # ---- ③ 判据（换行归一化后再比）----
    tg, tq = _norm(og), _norm(oq)
    try:
        with open(stem + '.gcc.out', 'w', encoding='utf-8', newline='\n') as f:
            f.write(tg)
        with open(stem + '.qcc.out', 'w', encoding='utf-8', newline='\n') as f:
            f.write(tq)
    except OSError:
        pass
    if tg == tq:
        return 'PASS', name, _brief(og, 90)

    a = tg.splitlines()
    b = tq.splitlines()
    diffs = []
    for i in range(max(len(a), len(b))):
        x = a[i] if i < len(a) else '<gcc 无此行>'
        y = b[i] if i < len(b) else '<qcc 无此行>'
        if x != y:
            diffs.append('    L%d  gcc[%s]  qcc[%s]' % (i + 1, x.strip(), y.strip()))
    return 'FAIL', name, '\n'.join(diffs[:8])


def main():
    argv = sys.argv[1:]
    cc = DEFAULT_CC
    keep = False
    only = []
    do_list = False
    codegen = None
    flags = []
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == '--list':
            do_list = True
        elif a == '--keep':
            keep = True
        elif a == '--flags' and i + 1 < len(argv):
            # 追加传给 qcc 的额外参数（可重复，如 --flags -O2 --flags --no-mid-all）
            flags.append(argv[i + 1]); i += 1
        elif a == '--codegen' and i + 1 < len(argv):
            codegen = argv[i + 1]
            if codegen not in ('default', 'legacy', 'ir'):
                print('未知 --codegen 模式: ' + codegen + '（允许 default/legacy/ir）')
                return 2
            i += 1
        elif a == '--cc' and i + 1 < len(argv):
            cc = argv[i + 1]
            i += 1
        elif a.startswith('--'):
            print('未知参数: ' + a)
            return 2
        else:
            only.append(a)
        i += 1

    names = list_anchors()
    if only:
        names = [n for n in names if any(n.startswith(o) or o in n for o in only)]
    if do_list:
        print('锚 %d 个（目录 %s）:' % (len(names), ANCHOR_DIR))
        for n in names:
            print('  ' + n)
        return 0
    if not names:
        print('没有找到锚（%s）' % ANCHOR_DIR)
        return 2

    cc_path = cc if os.path.isabs(cc) else os.path.join(ROOT, cc)
    if not os.path.exists(cc_path):
        print('[失败] 编译器不存在: %s' % cc_path)
        return 2
    import hashlib
    cc_sha = hashlib.sha256(open(cc_path, 'rb').read()).hexdigest()[:8].upper()

    stamp = time.strftime('%Y%m%d_%H%M%S')
    outdir = os.path.join(OUT_ROOT, 'anchors_' + stamp)
    os.makedirs(outdir, exist_ok=True)

    print('=' * 74)
    print('语义锚 · gcc 输出 == qcc 输出')
    print('  时间   : %s' % time.strftime('%Y-%m-%d %H:%M:%S'))
    print('  编译器 : %s  (sha8=%s)' % (os.path.basename(cc_path), cc_sha))
    print('  后端   : %s' % (codegen or 'default(继承环境)'))
    if flags:
        print('  额外参数: %s' % ' '.join(flags))
    print('  锚目录 : %s' % ANCHOR_DIR)
    print('  产物   : %s%s' % (outdir, '' if keep else '  (跑完删除，--keep 保留)'))
    if codegen is None and os.environ.get('QCC_CODEGEN'):
        print('  ⚠ QCC_CODEGEN=%s 环境变量存在，会改变 qcc 后端！' % os.environ['QCC_CODEGEN'])
    print('=' * 74)

    t0 = time.time()
    rows = []
    for n in names:
        st, nm, info = one(n, cc_path, outdir, codegen=codegen, flags=flags)
        rows.append((st, nm, info))
        mark = {'PASS': 'PASS', 'FAIL': '**FAIL**', 'COMPILE-FAIL': 'NO-COMPILE',
                'RUN-CRASH': 'CRASH', 'ANCHOR-BAD': 'ANCHOR-BAD', 'SKIP': 'SKIP'}[st]
        print('[%s] %s' % (mark, nm))
        if st != 'PASS' and info:
            print(info)

    cnt = {}
    for st, _, _ in rows:
        cnt[st] = cnt.get(st, 0) + 1
    dt = time.time() - t0

    print('-' * 74)
    print('结果: ' + '  '.join('%s=%d' % (k, cnt[k]) for k in
                               ('PASS', 'FAIL', 'COMPILE-FAIL', 'RUN-CRASH', 'ANCHOR-BAD', 'SKIP')
                               if k in cnt))
    print('用时 %.1fs' % dt)
    print('语义锚: %d/%d PASS' % (cnt.get('PASS', 0), len(names)))

    # 落一份报告
    rep = os.path.join(outdir, 'ANCHORS_REPORT.txt')
    with open(rep, 'w', encoding='utf-8', newline='\n') as f:
        f.write('# 语义锚报告  %s\n' % time.strftime('%Y-%m-%d %H:%M:%S'))
        f.write('# 编译器 %s sha8=%s\n' % (os.path.basename(cc_path), cc_sha))
        f.write('# 后端   %s\n' % (codegen or 'default'))
        f.write('# 判据   gcc -O0 运行输出 == qcc 运行输出\n\n')
        for st, nm, info in rows:
            f.write('%-14s %s\n' % (st, nm))
            if st != 'PASS' and info:
                f.write(info + '\n')
        f.write('\n' + '  '.join('%s=%d' % (k, v) for k, v in cnt.items()) + '\n')
    print('报告: ' + rep)

    if not keep:
        for f in os.listdir(outdir):
            if f.endswith('.exe') or f.endswith('.o'):
                try:
                    os.remove(os.path.join(outdir, f))
                except OSError:
                    pass

    if cnt.get('ANCHOR-BAD'):
        return 2
    if cnt.get('FAIL') or cnt.get('COMPILE-FAIL') or cnt.get('RUN-CRASH'):
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
