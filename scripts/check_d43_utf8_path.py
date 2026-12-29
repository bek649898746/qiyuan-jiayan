#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""check_d43_utf8_path —— D43 中文路径根治守门判据（2026-12-29 虾米 · 施工表 0-B）。

口径（真跑 编译器 真路径，产 可执行 文件 并 运行 验 输出）：
  D1 探针 A：源内 `#include "头文.h"`（UTF-8 中文头名）→ rc=0 且 运行 输出 `7`。
  D2 守不倒退 · ASCII 头：`#include "h.h"` → rc=0 且 输出 `9`。
  D3 扩展 · 子目录中文头：`#include "子目录/中文头2.h"` → rc=0 且 输出 `11`。
  D4 守不倒退 · 命令行中文路径：cwd=中文目录、参数 `测试.c -o 结果.exe` → rc=0，`结果.exe` 存在 且 输出 `中文目录OK`。
  D5 扩展 · `-c` 模式 中文头：rc=0 且 `.o` 非空。
（ELF 侧：D43 只动 Windows 边界（CreateFileW/宽转码），Linux 宿主 加载库 返回空 → fopen 直通；
 由 check_elf_selfhost 5/5 守。）

用法: python -X utf8 scripts/check_d43_utf8_path.py [--cc qcc_zh_seed.exe]
退出码: 0 = PASS / 1 = RED / 2 = 环境缺
"""
import argparse
import os
import shutil
import subprocess
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RT = os.path.join(REPO, 'srclib', 'qcc_rt.c')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(REPO, 'qcc_zh_seed.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(REPO, a.cc)
    if not os.path.exists(cc):
        print('[环境] 找不到编译器: %s' % cc)
        return 2
    env = dict(os.environ)
    env['QCC_RT_PATH'] = RT
    for k in list(env):
        if k.startswith('QCC_DBG') or k in ('QCC_CODEGEN', 'QCC_DUMP', 'QCC_MID_OFF', 'QCC_IR_STATS', 'QCC_NO_UTF8_PATH'):
            env.pop(k, None)
    work = tempfile.mkdtemp(prefix='qcc_d43_')
    bad = []
    info = []
    try:
        os.makedirs(os.path.join(work, '子目录'), exist_ok=True)
        os.makedirs(os.path.join(work, '中文目录'), exist_ok=True)
        open(os.path.join(work, '头文.h'), 'w', encoding='utf-8', newline='\n').write('int 常数 = 7;\n')
        open(os.path.join(work, '用头.c'), 'w', encoding='utf-8', newline='\n').write(
            '#include <stdio.h>\n#include "头文.h"\nint main(void) { printf("%d\\n", 常数); return 0; }\n')
        open(os.path.join(work, 'h.h'), 'w', encoding='utf-8', newline='\n').write('int hval = 9;\n')
        open(os.path.join(work, '用ascii.c'), 'w', encoding='utf-8', newline='\n').write(
            '#include <stdio.h>\n#include "h.h"\nint main(void) { printf("%d\\n", hval); return 0; }\n')
        open(os.path.join(work, '子目录', '中文头2.h'), 'w', encoding='utf-8', newline='\n').write('int 常数2 = 11;\n')
        open(os.path.join(work, '用子目录.c'), 'w', encoding='utf-8', newline='\n').write(
            '#include <stdio.h>\n#include "子目录/中文头2.h"\nint main(void) { printf("%d\\n", 常数2); return 0; }\n')
        open(os.path.join(work, '中文目录', '测试.c'), 'w', encoding='utf-8', newline='\n').write(
            '#include <stdio.h>\nint main(void) { printf("中文目录OK\\n"); return 0; }\n')

        def run(args, cwd):
            r = subprocess.run([cc] + args, cwd=cwd, env=env, capture_output=True, timeout=180)
            return r.returncode, ((r.stdout or b'') + (r.stderr or b'')).decode('utf-8', 'replace')

        def run_exe(p, cwd):
            try:
                x = subprocess.run([p], cwd=cwd, capture_output=True, timeout=60)
                return x.returncode, (x.stdout or b'').decode('utf-8', 'replace')
            except Exception as e:
                return -1, str(e)

        # D1
        exe = os.path.join(work, 'a.exe')
        rc, out = run([os.path.join(work, '用头.c'), '-o', exe], work)
        if rc != 0 or not os.path.exists(exe):
            bad.append('D1 源内中文头 `#include "头文.h"` rc=%d: %s' % (rc, out.strip().splitlines()[-1][:120] if out.strip() else ''))
        else:
            xrc, xo = run_exe(exe, work)
            if xrc != 0 or xo.strip() != '7':
                bad.append('D1 运行 输出 %r (期望 7)' % xo.strip())
            else:
                info.append('D1 探针A 源内中文头: rc=0, 输出 7')
        # D2
        exe = os.path.join(work, 'b.exe')
        rc, out = run([os.path.join(work, '用ascii.c'), '-o', exe], work)
        if rc != 0:
            bad.append('D2 ASCII 头 rc=%d' % rc)
        else:
            xrc, xo = run_exe(exe, work)
            if xo.strip() != '9':
                bad.append('D2 ASCII 头 输出 %r (期望 9)' % xo.strip())
            else:
                info.append('D2 ASCII 头: rc=0, 输出 9')
        # D3
        exe = os.path.join(work, 'c.exe')
        rc, out = run([os.path.join(work, '用子目录.c'), '-o', exe], work)
        if rc != 0:
            bad.append('D3 子目录中文头 rc=%d: %s' % (rc, out.strip()[-120:]))
        else:
            xrc, xo = run_exe(exe, work)
            if xo.strip() != '11':
                bad.append('D3 子目录中文头 输出 %r (期望 11)' % xo.strip())
            else:
                info.append('D3 子目录中文头: rc=0, 输出 11')
        # D4
        cwd4 = os.path.join(work, '中文目录')
        rc, out = run(['测试.c', '-o', '结果.exe'], cwd4)
        exe4 = os.path.join(cwd4, '结果.exe')
        if rc != 0 or not os.path.exists(exe4):
            bad.append('D4 命令行中文路径 rc=%d: %s' % (rc, out.strip().splitlines()[-1][:120] if out.strip() else ''))
        else:
            xrc, xo = run_exe(exe4, cwd4)
            if xo.strip() != '中文目录OK':
                bad.append('D4 运行 输出 %r (期望 中文目录OK)' % xo.strip())
            else:
                info.append('D4 命令行中文路径 (中文目录 cwd + 中文参数 + 中文输出): rc=0, 输出 中文目录OK')
        # D5
        obj = os.path.join(work, '用头.o')
        rc, out = run([os.path.join(work, '用头.c'), '-c', '-o', obj], work)
        if rc != 0 or not os.path.exists(obj) or os.path.getsize(obj) <= 0:
            bad.append('D5 -c 中文头 rc=%d' % rc)
        else:
            info.append('D5 -c 中文头: rc=0, .o %d B' % os.path.getsize(obj))
    finally:
        shutil.rmtree(work, ignore_errors=True)
    for x in info:
        print('[info] ' + x)
    if bad:
        for b in bad:
            print('[FAIL] ' + b)
        print('== D43 中文路径 判据: RED ==')
        return 1
    print('== D43 中文路径 判据: PASS ==')
    return 0


if __name__ == '__main__':
    sys.exit(main())
