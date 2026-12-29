#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""check_ir_zh_path —— 中文路径打通 判据（D1656 · 24 条用例 + 防假绿 8 条；包 E · 2026-12-30 虾米）。

来路：`_施工单_中文路径打通_启元_20261229.md` §四「判据（必须落地）」。前缀必须 `check_ir_`（run_ir_checks 只选 check_ir_*/check_mid_*）。
自带 RT 路径探测（runner 会 pop QCC_RT_PATH）；不改语言特性映射；不加 O2 归因豁免。

24 条（硬红一票否决 ⟹ exit 1）：
  硬红 P1 同目录中文 include · P2 中文子目录 · P3 反斜杠 · P4 `-I 中文目录` · P5 `-I "中文 目录"`(含空格)
       N1 ASCII 对照 h.h · N2 全 ASCII 基线
       E1/E2 ELF 中文 include（WSL；rc=0 输出 7 且 rc≠139）
       C1 BOM + 中文路径 · C2 CRLF + 中文路径
       T1 命令行中文源名 + 中文 -o 同时（命令行类：GetACP()!=936 ⟹ SKIP 计数报出）
  守绿 P6 `-o 中文.exe` · P7 `-c 中文.o`(>0) · P8 中文名可执行运行 · P9 中文 cwd · P10 多级中文路径 · P11 多重中文
  响亮拒绝/禁崩 P12 `__FILE__` 全 UTF-8 可解（或响亮拒绝）· N3 超长中文头名（~300 字, 不许静默截断/崩）· C3 非法 UTF-8 头名 · C4 U+FFFD
  负例 P13 不存在中文头 · P14 不存在中文源（rc≠0 且消息含该中文名、可 UTF-8 解码）

防假绿 8 条（写在本脚本里）：① 比 stdout 不只 rc ② 必带负例 ③ 必带 ASCII 对照 ④ ELF 断言 rc>=0 且 rc!=139
  ⑤ 命令行类 GetACP()!=936 ⟹ SKIP 并计数报出 ⑥ 产物验存在可运行 ⑦ 硬红一票否决 exit 1 ⑧ 无 O2 归因豁免

用法: python -X utf8 scripts/check_ir_zh_path.py [--cc qcc_zh_seed.exe] [--elf-cc qcc_zh_seed_elf]
退出码: 0 PASS / 1 RED / 2 环境缺（编译器/RT 缺）
"""
import argparse
import os
import shutil
import subprocess
import sys
import tempfile

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def get_acp():
    try:
        import ctypes
        return int(ctypes.windll.kernel32.GetACP())
    except Exception:
        return -1


def wsl_path(p):
    p = p.replace('\\', '/')
    if len(p) > 1 and p[1] == ':':
        return '/mnt/' + p[0].lower() + p[2:]
    return p


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(REPO, 'qcc_zh_seed.exe'))
    ap.add_argument('--elf-cc', default=os.path.join(REPO, 'qcc_zh_seed_elf'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(REPO, a.cc)
    elfcc = a.elf_cc if os.path.isabs(a.elf_cc) else os.path.join(REPO, a.elf_cc)
    rt = os.path.join(REPO, 'srclib', 'qcc_rt.c')
    if not os.path.exists(cc):
        print('[环境] 编译器不存在: %s' % cc)
        return 2
    if not os.path.exists(rt):
        print('[环境] RT 不存在: %s（本判据 自带 RT 探测）' % rt)
        return 2
    env = dict(os.environ)
    env['QCC_RT_PATH'] = rt
    for k in list(env):
        if k.startswith('QCC_DBG') or k in ('QCC_CODEGEN', 'QCC_DUMP', 'QCC_MID_OFF', 'QCC_IR_STATS'):
            env.pop(k, None)

    wd = tempfile.mkdtemp(prefix='_zhpath_')
    results = []  # (tag, ok, note)  ok: True/False/None(skip)

    def add(tag, ok, note):
        results.append((tag, ok, note))
        print('%-3s %-4s %-8s %s' % ('[SKIP]' if ok is None else ('[OK]' if ok else '[FAIL]'), tag,
                                    {True: 'PASS', False: 'FAIL', None: 'SKIP'}[ok], note[:140]))

    def comp(src, out_args, extra=None, cwd=None):
        argv = [cc] + (extra or []) + [src] + out_args
        try:
            r = subprocess.run(argv, cwd=cwd or wd, env=env, capture_output=True, timeout=90)
        except subprocess.TimeoutExpired:
            return 99, b'', b'TIMEOUT'
        return r.returncode, r.stdout or b'', r.stderr or b''

    def runexe(exe):
        try:
            r = subprocess.run([exe], cwd=os.path.dirname(exe), capture_output=True, timeout=30)
            return r.returncode, r.stdout or b''
        except Exception:
            return 99, b''

    def wr(rel, data):
        p = os.path.join(wd, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        if isinstance(data, str):
            data = data.encode('utf-8')
        open(p, 'wb').write(data)
        return p

    HDR = '#define 值 7\n'
    PROG_DIR = '#include <stdio.h>\n#include "头文件.h"\n整 主(空) { 输出("%d\\n", 值); 返 0; }\n'
    PROG_ASCII = '#include <stdio.h>\nint main(void){ printf("7\\n"); return 0; }\n'

    try:
        # ---------- 公共素材 ----------
        wr('p1/头文件.h', HDR)
        wr('p1/p1.c', PROG_DIR)
        wr('p2/子目录/头文件.h', HDR)
        wr('p2/p2.c', '#include <stdio.h>\n#include "子目录/头文件.h"\n整 主(空) { 输出("%d\\n", 值); 返 0; }\n')
        wr('p3/子目录/头文件.h', HDR)
        wr('p3/p3.c', '#include <stdio.h>\n#include "子目录\\\\头文件.h"\n整 主(空) { 输出("%d\\n", 值); 返 0; }\n')
        wr('p4/包含/头文件.h', HDR)
        wr('p4/p4.c', PROG_DIR)
        wr('p5/中文 目录/头文件.h', HDR)
        wr('p5/p5.c', PROG_DIR)
        wr('n1/h.h', HDR)
        wr('n1/n1.c', '#include <stdio.h>\n#include "h.h"\n整 主(空) { 输出("%d\\n", 值); 返 0; }\n')
        wr('n2/n2.c', PROG_ASCII)
        # C1 BOM + 中文路径
        wr('c1/头文件.h', HDR)
        wr('c1/c1.c', b'\xef\xbb\xbf' + PROG_DIR.encode('utf-8'))
        # C2 CRLF + 中文路径
        wr('c2/头文件.h', HDR)
        wr('c2/c2.c', PROG_DIR.replace('\n', '\r\n'))
        # P6/P7/P8/P9/P10/P11
        wr('p6/头文件.h', HDR)
        wr('p6/p6.c', PROG_DIR)
        wr('p7/头文件.h', HDR)
        wr('p7/p7.c', PROG_DIR)
        wr('p9/中文工作目录/头文件.h', HDR)
        wr('p9/中文工作目录/p9.c', PROG_DIR)
        wr('p10/一级/二级/三级/深头.h', HDR)
        wr('p10/p10.c', '#include <stdio.h>\n#include "一级/二级/三级/深头.h"\n整 主(空) { 输出("%d\\n", 值); 返 0; }\n')
        wr('p11/中文目录/中文头.h', HDR)
        wr('p11/中文目录/源文件.c', '#include <stdio.h>\n#include "中文头.h"\n整 主(空) { 输出("%d\\n", 值); 返 0; }\n')
        # P12 __FILE__
        wr('p12/中文文件.c', '#include <stdio.h>\nint main(void){ printf("%s\\n", __FILE__); return 0; }\n')
        # T1 命令行中文源名 + 中文 -o
        wr('t1/头文件.h', HDR)
        wr('t1/中文源.c', PROG_DIR)
        # 负例 P13/P14
        wr('p13/p13.c', '#include <stdio.h>\n#include "不存在头.h"\n整 主(空) { 返 0; }\n')
        # C3 非法 UTF-8 头名 / C4 U+FFFD
        wr('c3/c3.c', b'#include "\xe5\xa4\xb4\xff\xe5\xa4\xb4.h"\nint main(void){return 0;}\n')
        wr('c4/c4.c', '#include "\ufffd\ufffd.h"\nint main(void){return 0;}\n')
        # N3 超长中文头名（~300 字）
        wr('n3/n3.c', '#include "%s.h"\nint main(void){return 0;}\n' % ('长' * 300))

        # ---------- 硬红 P1..P5 ----------
        for tag, sub, extra in (('P1', 'p1/p1.c', None), ('P2', 'p2/p2.c', None), ('P3', 'p3/p3.c', None),
                                ('P4', 'p4/p4.c', ['-I', os.path.join(wd, 'p4', '包含')]),
                                ('P5', 'p5/p5.c', ['-I', os.path.join(wd, 'p5', '中文 目录')])):
            exe = os.path.join(wd, tag + '.exe')
            rc, so, se = comp(sub, ['-o', exe], extra)
            out = b''
            if rc == 0 and os.path.exists(exe):
                _, out = runexe(exe)
            ok = (rc == 0 and os.path.exists(exe) and out.strip() == b'7')
            add(tag, ok, 'rc=%d out=%r' % (rc, out[:30]))
        # N1/N2 ASCII 对照
        exe = os.path.join(wd, 'n1.exe')
        rc, so, se = comp('n1/n1.c', ['-o', exe])
        out = runexe(exe)[1] if (rc == 0 and os.path.exists(exe)) else b''
        add('N1', rc == 0 and out.strip() == b'7', 'ASCII 对照 h.h rc=%d out=%r' % (rc, out[:20]))
        exe = os.path.join(wd, 'n2.exe')
        rc, so, se = comp('n2/n2.c', ['-o', exe])
        out = runexe(exe)[1] if (rc == 0 and os.path.exists(exe)) else b''
        add('N2', rc == 0 and out.strip() == b'7', '全 ASCII 基线 rc=%d out=%r' % (rc, out[:20]))
        # C1/C2
        for tag, sub in (('C1', 'c1/c1.c'), ('C2', 'c2/c2.c')):
            exe = os.path.join(wd, tag + '.exe')
            rc, so, se = comp(sub, ['-o', exe])
            out = runexe(exe)[1] if (rc == 0 and os.path.exists(exe)) else b''
            add(tag, rc == 0 and out.strip() == b'7', 'rc=%d out=%r' % (rc, out[:20]))

        # ---------- 守绿 P6..P11 ----------
        exe = os.path.join(wd, '输出.exe')
        rc, so, se = comp('p6/p6.c', ['-o', exe])
        add('P6', rc == 0 and os.path.exists(exe) and os.path.getsize(exe) > 0, '-o 中文.exe rc=%d sz=%d' % (
            rc, os.path.getsize(exe) if os.path.exists(exe) else 0))
        out = runexe(exe)[1] if os.path.exists(exe) else b''
        add('P8', out.strip() == b'7', '中文名可执行 运行 out=%r' % out[:20])
        obj = os.path.join(wd, '中文.o')
        rc, so, se = comp('p7/p7.c', ['-c', '-o', obj])
        add('P7', rc == 0 and os.path.exists(obj) and os.path.getsize(obj) > 0, '-c 中文.o rc=%d sz=%d' % (
            rc, os.path.getsize(obj) if os.path.exists(obj) else 0))
        cwd9 = os.path.join(wd, 'p9', '中文工作目录')
        exe9 = os.path.join(cwd9, 'out9.exe')
        rc, so, se = comp('p9.c', ['-o', exe9], None, cwd=cwd9)
        out = runexe(exe9)[1] if (rc == 0 and os.path.exists(exe9)) else b''
        add('P9', rc == 0 and out.strip() == b'7', '中文 cwd rc=%d out=%r' % (rc, out[:20]))
        exe = os.path.join(wd, 'p10.exe')
        rc, so, se = comp('p10/p10.c', ['-o', exe])
        out = runexe(exe)[1] if (rc == 0 and os.path.exists(exe)) else b''
        add('P10', rc == 0 and out.strip() == b'7', '多级中文路径 rc=%d out=%r' % (rc, out[:20]))
        exe = os.path.join(wd, 'p11', '中文目录', '输出11.exe')
        rc, so, se = comp(os.path.join('中文目录', '源文件.c'), ['-o', exe], None, cwd=os.path.join(wd, 'p11'))
        out = runexe(exe)[1] if (rc == 0 and os.path.exists(exe)) else b''
        add('P11', rc == 0 and out.strip() == b'7', '多重中文 rc=%d out=%r' % (rc, out[:20]))

        # ---------- T1 命令行中文源名 + 中文 -o（命令行类：ACP 门） ----------
        acp = get_acp()
        if acp != 936:
            add('T1', None, 'GetACP()=%s != 936 ⟹ SKIP 计数报出（命令行类 环境前提）' % acp)
        else:
            exe = os.path.join(wd, 't1', '中文输出.exe')
            rc, so, se = comp('中文源.c', ['-o', exe], None, cwd=os.path.join(wd, 't1'))
            out = runexe(exe)[1] if (rc == 0 and os.path.exists(exe)) else b''
            add('T1', rc == 0 and out.strip() == b'7', '命令行中文源名+中文-o rc=%d out=%r' % (rc, out[:20]))

        # ---------- 允许响亮拒绝 / 禁崩 ----------
        # P12 __FILE__（rc=0 且 输出 UTF-8 可解；或 响亮拒绝 rc!=0 且 !=139）
        exe = os.path.join(wd, 'p12.exe')
        rc, so, se = comp('中文文件.c', ['-o', exe], None, cwd=os.path.join(wd, 'p12'))
        if rc == 0 and os.path.exists(exe):
            _, out = runexe(exe)
            try:
                s = out.decode('utf-8')
                ok = (len(s.strip()) > 0 and '中文文件' in s)
            except Exception:
                ok = False
            add('P12', ok, '__FILE__ 输出=%r（UTF-8 可解 且含 文件名）' % out[:60])
        else:
            add('P12', (rc != 139 and rc != 99 and len(se) > 0), '响亮拒绝 rc=%d err=%r' % (rc, se[:40]))
        # N3 超长中文头名
        rc, so, se = comp('n3/n3.c', ['-o', os.path.join(wd, 'n3.exe')])
        try:
            se_s = se.decode('utf-8', 'replace')
        except Exception:
            se_s = ''
        ok = (rc != 0 and rc != 139 and rc != 99 and len(se_s.strip()) > 0)
        add('N3', ok, '超长中文头名 rc=%d 响亮=%s' % (rc, len(se_s.strip()) > 0))
        # C3 非法 UTF-8 头名 / C4 U+FFFD
        for tag, sub in (('C3', 'c3/c3.c'), ('C4', 'c4/c4.c')):
            rc, so, se = comp(sub, ['-o', os.path.join(wd, tag + '.exe')])
            ok = (rc != 0 and rc != 139 and rc != 99)
            add(tag, ok, 'rc=%d err=%r' % (rc, se[:50]))
        # 负例 P13/P14
        rc, so, se = comp('p13/p13.c', ['-o', os.path.join(wd, 'p13.exe')])
        try:
            st = se.decode('utf-8')
            ok13 = (rc != 0 and rc != 139 and '不存在头' in st)
        except Exception:
            ok13 = False
        add('P13', ok13, '不存在中文头 rc=%d 消息含名=%s' % (rc, ok13))
        # P14 不存在的中文源文件
        rc, so, se = comp('不存在的源文件.c', ['-o', os.path.join(wd, 'p14.exe')])
        try:
            st = se.decode('utf-8')
            ok14 = (rc != 0 and rc != 139 and '不存在的源文件' in st)
        except Exception:
            ok14 = False
        add('P14', ok14, '不存在中文源 rc=%d 消息含名=%s' % (rc, ok14))

        # ---------- E1/E2 ELF（WSL） ----------
        elf_ok = False
        if not os.path.exists(elfcc):
            add('E1', None, 'ELF 编译器缺: %s ⟹ SKIP 计数' % elfcc)
            add('E2', None, 'ELF 编译器缺 ⟹ SKIP 计数')
        else:
            # 检 WSL 可用
            try:
                w = subprocess.run(['wsl', '-e', 'bash', '-lc', 'echo WSL_OK'], capture_output=True, timeout=60)
                wsl_up = (w.returncode == 0 and b'WSL_OK' in (w.stdout or b''))
            except Exception:
                wsl_up = False
            if not wsl_up:
                add('E1', None, 'WSL 不可用 ⟹ SKIP 计数')
                add('E2', None, 'WSL 不可用 ⟹ SKIP 计数')
            else:
                ew = os.path.join(wd, 'elf')
                os.makedirs(ew, exist_ok=True)
                wr('elf/头文件.h', HDR)
                wr('elf/用头.c', PROG_DIR)
                wr('elf/子目录/头文件.h', HDR)
                wr('elf/用子.c', '#include <stdio.h>\n#include "子目录/头文件.h"\n整 主(空) { 输出("%d\\n", 值); 返 0; }\n')
                sh = ('set -u\nCC=%s\ncd "%s" || exit 9\n'
                      '"$CC" 用头.c -o t4.elf >/dev/null 2>t4.err; r1=$?\n'
                      'o1=""; [ -x t4.elf ] && o1=$(./t4.elf)\n'
                      'echo "E1 rc=$r1 out=$o1"\n'
                      '"$CC" 用子.c -o t5.elf >/dev/null 2>t5.err; r2=$?\n'
                      'o2=""; [ -x t5.elf ] && o2=$(./t5.elf)\n'
                      'echo "E2 rc=$r2 out=$o2"\n') % (wsl_path(elfcc), wsl_path(ew))
                sp = os.path.join(wd, 'elf_run.sh')
                open(sp, 'w', encoding='utf-8', newline='\n').write(sh)
                try:
                    rr = subprocess.run(['wsl', '-e', 'bash', wsl_path(sp)], capture_output=True, timeout=300)
                    so = (rr.stdout or b'').decode('utf-8', 'replace')
                except Exception as e:
                    so = ''
                    print('WSL err:', e)
                for tag in ('E1', 'E2'):
                    line = [l for l in so.splitlines() if l.startswith(tag + ' ')]
                    if not line:
                        add(tag, False, 'WSL 输出缺 %s 行' % tag)
                        continue
                    l = line[0]
                    rc_s = l.split('rc=')[1].split()[0]
                    out_s = l.split('out=')[1] if 'out=' in l else ''
                    try:
                        rc_i = int(rc_s)
                    except Exception:
                        rc_i = -999
                    ok = (rc_i == 0 and out_s.strip() == '7' and rc_i != 139)
                    add(tag, ok, '%s（ELF 禁 139：rc=%d）' % (l, rc_i))
                    elf_ok = elf_ok or ok
    finally:
        shutil.rmtree(wd, ignore_errors=True)

    fails = [t for t, ok, _ in results if ok is False]
    skips = [t for t, ok, _ in results if ok is None]
    print('---')
    print('合计 %d 条：PASS=%d FAIL=%d SKIP=%d' % (len(results), len(results) - len(fails) - len(skips), len(fails), len(skips)))
    if skips:
        print('[SKIP 计数报出] %s' % ','.join(skips))
    if fails:
        print('[FAIL] 中文路径判据 不闭合: %s' % ','.join(fails))
        return 1
    print('[PASS] 中文路径打通：24 条 用例（PASS=%d SKIP=%d）· 硬红一票否决 · 防假绿 8 条内建' % (
        len(results) - len(skips), len(skips)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
