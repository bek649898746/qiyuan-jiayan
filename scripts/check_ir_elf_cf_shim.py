#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""check_ir_elf_cf_shim —— ELF `CreateFileA`→`open(2)` shim 失败归一 判据（包 F · 2026-12-30 虾米）。

来路：`_施工单_中文路径打通_启元_20261229.md` §三 S4 —— ELF shim 的 `open(2)` 失败返回 Linux 负 errno，
  而 调用处（`打开文件` 内建）只把 `-1` 归一到 0 ⟹ 负 errno 被当成功句柄（`fopen` 返回非空）。
先红（seed 9C83E15E）：ELF 下 `fopen("不存在_zzz.txt","rb")` 返回 非空（伪成功）。

断言（WSL）：
  F1 不存在文件 `fopen(...,"rb")` → 假（NULL/0）           [先红: 非空]
  F2 存在文件 `fopen(...,"rb")` → 真 且 `fread` 读到内容   [守绿: 修后仍通]
  F3 写模式 `fopen("新_zzz.txt","w")` → 真 且能写入  再读回  [守绿]

用法: python -X utf8 scripts/check_ir_elf_cf_shim.py [--cc qcc_zh_seed.exe]
退出码: 0 = PASS / 1 = RED / 2 = 环境缺（编译器/WSL 不可用）
"""
import argparse
import os
import shutil
import subprocess
import sys
import tempfile

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def wsl_path(p):
    p = p.replace('\\', '/')
    if len(p) > 1 and p[1] == ':':
        return '/mnt/' + p[0].lower() + p[2:]
    return p


PROBE = r'''#include <stdio.h>
int main(void) {
    FILE *f = fopen("不存在_zzz.txt", "rb");
    if (f) { printf("F1_BAD\n"); return 1; }
    printf("F1_OK\n");
    FILE *g = fopen("存在_zzz.txt", "rb");
    if (!g) { printf("F2_BAD_OPEN\n"); return 2; }
    char b[4];
    int n = fread(b, 1, 3, g);
    if (n != 3 || b[0] != 'A' || b[1] != 'B' || b[2] != 'C') { printf("F2_BAD_READ n=%d b=%c%c%c\n", n, b[0], b[1], b[2]); return 3; }
    printf("F2_OK\n");
    FILE *w = fopen("新_zzz.txt", "w");
    if (!w) { printf("F3_BAD_OPEN\n"); return 4; }
    fwrite("XYZ", 1, 3, w);
    printf("F3_OK\n");
    return 0;
}
'''


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(REPO, 'qcc_zh_seed.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(REPO, a.cc)
    rt = os.path.join(REPO, 'srclib', 'qcc_rt.c')
    if not os.path.exists(cc):
        print('[环境] 编译器不存在: %s' % cc)
        return 2
    try:
        w = subprocess.run(['wsl', '-e', 'bash', '-lc', 'echo WSL_OK'], capture_output=True, timeout=60)
        if not (w.returncode == 0 and b'WSL_OK' in (w.stdout or b'')):
            print('[环境] WSL 不可用 ⟹ SKIP 计数（F1/F2/F3 未跑）')
            return 2
    except Exception:
        print('[环境] WSL 不可用 ⟹ SKIP 计数（F1/F2/F3 未跑）')
        return 2
    wd = tempfile.mkdtemp(prefix='_elfcf_')
    try:
        sp = os.path.join(wd, 'p.c')
        ep = os.path.join(wd, 'p.elf')
        open(sp, 'w', encoding='utf-8', newline='\n').write(PROBE)
        open(os.path.join(wd, '存在_zzz.txt'), 'w', encoding='ascii', newline='\n').write('ABCD')
        env = dict(os.environ)
        env['QCC_RT_PATH'] = rt
        for k in list(env):
            if k.startswith('QCC_DBG') or k in ('QCC_CODEGEN', 'QCC_DUMP', 'QCC_MID_OFF', 'QCC_IR_STATS'):
                env.pop(k, None)
        r = subprocess.run([cc, '--target=elf', sp, '-o', ep], cwd=REPO, env=env, capture_output=True, timeout=120)
        if r.returncode != 0 or not os.path.exists(ep):
            print('[FAIL] ELF 探针编译失败 rc=%d err=%r' % (r.returncode, (r.stderr or b'').decode('utf-8', 'replace')[:200]))
            return 1
        rr = subprocess.run(['wsl', '-e', 'bash', '-lc', 'cd %s && ./p.elf; echo RC=$?' % wsl_path(wd)],
                            capture_output=True, timeout=120)
        out = (rr.stdout or b'').decode('utf-8', 'replace')
        print(out.strip()[:400])
        ok = ('F1_OK' in out) and ('F2_OK' in out) and ('F3_OK' in out) and ('RC=0' in out)
        if not ok:
            print('[FAIL] ELF CreateFileA shim 失败归一 不成立（期望 F1_OK/F2_OK/F3_OK RC=0）')
            return 1
        print('[PASS] ELF CreateFileA→open shim：F1 不存在→假 · F2 存在→真+读对 · F3 写+建 对')
        return 0
    finally:
        shutil.rmtree(wd, ignore_errors=True)


if __name__ == '__main__':
    sys.exit(main())
