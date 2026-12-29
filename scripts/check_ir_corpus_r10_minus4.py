#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""check_ir_corpus_r10_minus4 —— 语料 SAME −4（隔离全量第十轮 · aead3c05f 回归）判据（包 A · 2026-12-30 虾米）。

来路：`_回执_隔离全量第十轮_启元_20261229` §2④ —— 13 套语料 SAME 2090→2086（−4），归因提交 `aead3c05f`（12-28 13:18）：
  tcc 族（tcc.c / libtcc.c）→ `A1004 未消费 的 标识符 DEF`
  ffmpeg `libavformat/dovi_isom.c` → `A1001 未声明函数 'AV_WB'`
  curl `lib/asyn-thread.c` → `A1001 未声明函数 'swrite'`
根因（本轮已锁）：`aead3c05f` 把 `掩假`（`#if` 假分支 位图，**堆分配**）的清零套进 `若 (首清未做)`，
  首编跳过清零 ⟹ 堆残留位图 ⟹ 假分支掩码错 ⟹ 宏/记号 误吞/误留。修法 = 恢复 无条件 memset。

断言：
  A1 4 个回归语料 逐个 `-c` 编译 rc==0 且 产物存在（>0 字节）；
  A2 负控：不存在的文件 → rc!=0（防「什么都 rc=0」假绿）；
  A3 语料缺位（仓外 `D:\\qiyuan_home\\corpus` 无该文件）→ `[SKIP]` 计数并 打印报出（不静默 PASS；全缺 → rc=2 环境缺）。

用法: python -X utf8 scripts/check_ir_corpus_r10_minus4.py [--cc qcc_zh_seed.exe] [--corpus-root D:\\qiyuan_home\\corpus]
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
DEFAULT_CORPUS = r'D:\qiyuan_home\corpus'


def cases(root):
    tcc = os.path.join(root, 'tinycc-release_0_9_27')
    ff = os.path.join(root, 'FFmpeg-n6.1.1')
    curl = os.path.join(root, 'curl-curl-8_9_1')
    return [
        ('tcc.c', os.path.join(tcc, 'tcc.c'), ['-I', tcc]),
        ('libtcc.c', os.path.join(tcc, 'libtcc.c'), ['-I', tcc]),
        ('dovi_isom.c', os.path.join(ff, 'libavformat', 'dovi_isom.c'),
         ['-I', os.path.join(root, 'ffmpeg_compat.h'), '-D', '_WIN32=1', '-D', 'HAVE_AV_CONFIG_H=1']),
        ('asyn-thread.c', os.path.join(curl, 'lib', 'asyn-thread.c'),
         ['-I', os.path.join(root, 'curl_compat.h'), '-D', '_WIN32=1', '-D', '__MINGW32__=1',
          '-D', '__GNUC__=5', '-D', 'BUILDING_LIBCURL=1', '-D', 'CURL_DISABLE_LDAP=1', '-D', 'CURL_DISABLE_LDAPS=1']),
    ]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(REPO, 'qcc_zh_seed.exe'))
    ap.add_argument('--corpus-root', default=DEFAULT_CORPUS)
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(REPO, a.cc)
    if not os.path.exists(cc):
        print('[环境] 编译器不存在: %s' % cc)
        return 2
    wd = tempfile.mkdtemp(prefix='_r10minus4_')
    fails = []
    n_ok = n_skip = 0
    try:
        for name, src, flags in cases(a.corpus_root):
            if not os.path.exists(src):
                print('[SKIP] %-14s 语料缺位: %s' % (name, src))
                n_skip += 1
                continue
            obj = os.path.join(wd, name + '.o')
            try:
                r = subprocess.run([cc] + flags + [src, '-c', '-o', obj], cwd=REPO,
                                   capture_output=True, timeout=300)
            except subprocess.TimeoutExpired:
                fails.append('%s: TIMEOUT 300s' % name)
                print('[FAIL] %-14s TIMEOUT' % name)
                continue
            err = (r.stderr or b'').decode('utf-8', 'replace').strip()
            out = (r.stdout or b'').decode('utf-8', 'replace').strip()
            sz = os.path.getsize(obj) if os.path.exists(obj) else 0
            ok = (r.returncode == 0 and sz > 0)
            print('%-6s %-14s rc=%d obj=%d B  %s' % ('[OK]' if ok else '[FAIL]', name, r.returncode, sz,
                                                     (err or out).splitlines()[0][:120] if (err or out) else ''))
            if not ok:
                fails.append('%s rc=%d obj=%d err=%s' % (name, r.returncode, sz, err[:160]))
            else:
                n_ok += 1
        # A2 负控
        bad_src = os.path.join(wd, 'no_such_file_zzz_12345.c')
        rn = subprocess.run([cc, bad_src, '-c', '-o', os.path.join(wd, 'n.o')], cwd=REPO,
                            capture_output=True, timeout=60)
        neg_ok = (rn.returncode != 0)
        print('[%s] 负控 不存在文件 → rc=%d（期望 !=0）' % ('OK' if neg_ok else 'FAIL', rn.returncode))
        if not neg_ok:
            fails.append('负控: 不存在文件 rc=0（假绿）')
    finally:
        shutil.rmtree(wd, ignore_errors=True)

    if n_ok == 0 and n_skip == 4:
        print('[环境缺] 4/4 语料缺位（%s 不在）—— 未静默 PASS' % a.corpus_root)
        return 2
    if fails:
        print('[FAIL] 语料 R10−4 判据 不闭合: %s' % '; '.join(fails[:4]))
        return 1
    print('[PASS] 语料 R10−4: 4/4（域内 ok=%d skip=%d）· 负控 rc!=0' % (n_ok, n_skip))
    return 0


if __name__ == '__main__':
    sys.exit(main())
