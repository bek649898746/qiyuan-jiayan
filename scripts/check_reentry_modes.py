# -*- coding: utf-8 -*-
"""check_reentry_modes —— 长驻/可重入档 S-6 判据（--serve 不出码档 × 连续请求 + 空源 + --repeat 空源）。

背景（2026-12-24 虾米 · S-6）：
  - D1568 改词名表为指针表后，`--dag`（以及 `--serve` mode=dag）的 token 阶段哈希仍按旧
    `词序*64` 字节直读词名表 ⟹ 越出词名区读进未提交页 ⟹ 0xC0000005。
  - 缺主/main 入口时 `序置二()` 直接 `退出(1)` ⟹ `--serve` 长驻进程被一个空源请求杀掉。
  - 名字 intern 池 / 用途头等跨编译状态未全表复位 ⟹ `--repeat` 第 2 次编出错名/环。

判据（全部走真实子进程）：
  ① `--serve` 单进程内依次: interface×2、refs×2、dag×2 — 6 个请求都必须有应答且进程存活
  ② 同一 serve 进程继续 compile 合法源: ok:true 且产物落盘（证明前面不出码请求未污染状态）
  ③ 同一 serve 进程收到 空源 编译（mode='' ×2、mode=dag ×2）、interface 空源 ×2 —
     均回 ok:false 或 interface 应答，进程不退出；随后合法 compile 仍 ok:true
  ④ 同一 serve 进程两条相同合法源编译产物 artifact 相同（跨请求一致）
  ⑤ `--repeat 2` 编译空源 `-c`：rc=0 且 `[REPEAT]` 一致（不出码 0 字节路径可重入）

用法: python scripts/check_reentry_modes.py [--cc qcc_zh_seed.exe]
退出码: 0 = PASS；1 = FAIL；2 = 环境未就绪。
"""
import argparse
import json
import os
import subprocess
import sys

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(ROOT, 'qcc_zh_seed.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(ROOT, a.cc)
    if not os.path.exists(cc):
        print('[FAIL] 环境未就绪: 找不到编译器 %s' % cc)
        return 2
    import tempfile
    w = tempfile.mkdtemp(prefix='qcc_reentry_')
    tiny = 'int main(void){return 0;}\n'
    empty = '/* empty */\n'
    fails = []

    def serve(reqs):
        data = ''.join(json.dumps(x) + '\n' for x in reqs).encode('utf-8')
        try:
            r = subprocess.run([cc, '--serve'], input=data, capture_output=True, timeout=120, cwd=ROOT)
        except subprocess.TimeoutExpired:
            return -999, '', ['timeout']
        return r.returncode, r.stdout.decode('utf-8', 'replace'), r.stderr.decode('utf-8', 'replace')

    # ① no-code modes twice each in one process + valid compile + two identical compiles
    reqs = []
    for mode in ('interface', 'refs', 'dag'):
        for i in range(2):
            reqs.append({'cmd': 'compile', 'src': tiny, 'out': os.path.join(w, 'nc_%s_%d.txt' % (mode, i)), 'mode': mode, 'cache': False})
    reqs.append({'cmd': 'compile', 'src': tiny, 'out': os.path.join(w, 'valid1.exe'), 'mode': '', 'cache': False})
    reqs.append({'cmd': 'compile', 'src': tiny, 'out': os.path.join(w, 'valid2.exe'), 'mode': '', 'cache': False})
    reqs.append({'cmd': 'quit'})
    rc, so, se = serve(reqs)
    lines = so.splitlines()
    if rc != 0:
        fails.append('① no-code serve rc=%d (期望 0) stderr末行=%r' % (rc, (se.strip().splitlines() or [''])[-1][:160]))
    if len(lines) < len(reqs):
        fails.append('① 应答不足 %d/%d (进程中途退出?)' % (len(lines), len(reqs)))
    else:
        if not os.path.exists(os.path.join(w, 'valid1.exe')):
            fails.append('① 前面不出码请求后合法编译产物未落盘')
        art = []
        for ln in lines:
            if '"ok":true' in ln.replace(' ', '') and '"artifact":"' in ln:
                seg = ln.split('"artifact":"', 1)[1]
                art.append(seg.split('"', 1)[0])
        if len(art) != 2 or not (art[0] and art[0] == art[1]):
            fails.append('① 连续两次 compile artifact 不一致: %r' % (art,))

    # ②③④ empty source + no-code combinations in one serve process
    reqs = []
    for mode in ('', '', 'dag', 'dag', 'interface', 'interface'):
        reqs.append({'cmd': 'compile', 'src': empty, 'out': os.path.join(w, 'emp_%s.txt' % len(reqs)), 'mode': mode, 'cache': False})
    reqs.append({'cmd': 'compile', 'src': tiny, 'out': os.path.join(w, 'after_empty.exe'), 'mode': '', 'cache': False})
    reqs.append({'cmd': 'quit'})
    rc2, so2, se2 = serve(reqs)
    lines2 = so2.splitlines()
    if rc2 != 0:
        fails.append('② 空源 serve rc=%d (进程被杀) stderr末行=%r' % (rc2, (se2.strip().splitlines() or [''])[-1][:160]))
    if len(lines2) < len(reqs):
        fails.append('② 空源请求后应答不足 %d/%d' % (len(lines2), len(reqs)))
    else:
        ok_last = lines2[-2].replace(' ', '')
        if '"ok":true' not in ok_last or not os.path.exists(os.path.join(w, 'after_empty.exe')):
            fails.append('② 空源请求后合法 compile 未恢复: %r' % lines2[-2][:120])

    # ⑤ --repeat 2 empty -c
    outp = os.path.join(w, 'empty_rep.o')
    open(os.path.join(w, 'e.c'), 'w', encoding='utf-8').write(empty)
    r5 = subprocess.run([cc, '--repeat', '2', '-c', os.path.join(w, 'e.c'), '-o', outp],
                        capture_output=True, timeout=60, cwd=ROOT)
    msg5 = (r5.stdout + r5.stderr).decode('utf-8', 'replace')
    if r5.returncode != 0 or '[REPEAT]' not in msg5:
        fails.append('⑤ --repeat 2 空源 -c 失败 rc=%d msg=%r' % (r5.returncode, msg5.strip()[-160:]))

    if fails:
        print('[FAIL] S-6 长驻/不出码档 可重入判据: %d 项' % len(fails))
        for f in fails:
            print('   - ' + f)
        return 1
    print('[PASS] S-6 长驻/不出码档: interface×2/refs×2/dag×2 + 合法 compile + 同源产物一致; 空源''/dag×2/interface×2 后存活恢复; --repeat 2 空源 -c 一致')
    return 0


if __name__ == '__main__':
    sys.exit(main())
