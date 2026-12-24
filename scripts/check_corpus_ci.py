#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""check_corpus_ci —— CI 真实语料接线（仓内 lua 必跑；本机 corpus13/openssl/ffmpeg 就绪则抽样）

换尺 D9：把「≥1 个真实语料」真正接进 CI（此前 ci.yml 对 corpus13/openssl/cf-h1/ffmpeg 零命中）。
  1. lua 5.4.7（仓库内 tests/corpus/lua-5.4.7/src）⟹ 编译 34/34 + jyld 链接 + 真跑（check_corpus_lua）。
  2. openssl（$QCC_CORPUS_DIR/openssl-openssl-3.3.1 或 D:\qiyuan_home\corpus 下）就绪时：
     抽样编译 crypto/ebcdic.c（D1 红文件）+ crypto/param_build_set.c（内建头 #endif）。
  3. ffmpeg（$QCC_CORPUS_DIR/FFmpeg-n6.1.1 或 D:\qiyuan_home\corpus 下）就绪时：
     抽样编译 libavdevice/v4l2.c（D1 红文件）。
  4. corpus13 根：存在即打印就绪；不存在（CI runner）明确 [SKIP]，不失败。

用法: python -X utf8 scripts/check_corpus_ci.py --cc qcc_zh_v1.exe
退出码: 0 = PASS/SKIP 明确 / 1 = RED
"""
import argparse
import os
import subprocess
import sys

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, 'scripts'))
from qcc_tmp import tmp_dir  # noqa: E402


def compile_file(cc, src, inc, o, extra, w):
    cmd = [cc, '-c', src, '-o', o, '-I', inc] + extra
    r = subprocess.run(cmd, cwd=w, capture_output=True)
    out = ((r.stdout or b'') + (r.stderr or b'')).decode('utf-8', 'replace')
    return r.returncode, out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.environ.get('QCC_TEST_BIN') or os.path.join(REPO, 'qcc_zh_seed.exe'))
    ap.add_argument('--lua', default=os.path.join(REPO, 'tests', 'corpus', 'lua-5.4.7', 'src'))
    ap.add_argument('--corpus-root', default=os.environ.get('QCC_CORPUS_DIR', r'D:\qiyuan_home\corpus'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(REPO, a.cc)
    if not os.path.exists(cc):
        print('[RED] 编译器不存在: %s' % cc)
        return 1
    bad = []
    w = tmp_dir('qcc_corpus_ci')

    # 1) lua 仓内真实语料
    if os.path.isdir(a.lua):
        r = subprocess.run([sys.executable, '-X', 'utf8',
                            os.path.join(REPO, 'scripts', 'check_corpus_lua.py'),
                            '--cc', cc, '--lua', a.lua],
                           cwd=REPO, capture_output=True)
        out = ((r.stdout or b'') + (r.stderr or b'')).decode('utf-8', 'replace')
        tail = '\n'.join(out.strip().splitlines()[-4:])
        print('[corpus] lua 5.4.7: rc=%d\n%s' % (r.returncode, tail))
        if r.returncode != 0:
            bad.append('lua 语料 rc=%d' % r.returncode)
    else:
        print('[SKIP] lua 语料未就绪: %s' % a.lua)

    # 2) openssl（就绪则抽样）
    ossl_dir = os.path.join(a.corpus_root, 'openssl-openssl-3.3.1')
    ossl_compat = os.path.join(a.corpus_root, 'openssl_compat.h')
    if os.path.isdir(ossl_dir) and os.path.exists(ossl_compat):
        items = [('crypto/ebcdic.c', 'D1 A6116 #endif 注释'),
                 ('crypto/param_build_set.c', 'A6116 内建头 #endif')]
        for rel, tag in items:
            src = os.path.join(ossl_dir, rel.replace('/', os.sep))
            if not os.path.exists(src):
                bad.append('openssl 缺文件 %s' % rel)
                continue
            rc, out = compile_file(cc, src, ossl_compat, os.path.join(w, 'ossl_' + os.path.basename(rel) + '.o'), [], w)
            if rc != 0 or 'A6116' in out:
                bad.append('openssl/%s rc=%d %s' % (rel, rc, out.strip().replace('\n', ' ')[:160]))
            else:
                print('[corpus] openssl %-28s PASS（%s）' % (rel, tag))
    else:
        print('[SKIP] openssl 语料未就绪（%s / %s）' % (ossl_dir, ossl_compat))

    # 3) ffmpeg（就绪则抽样）
    ff_dir = os.path.join(a.corpus_root, 'FFmpeg-n6.1.1')
    ff_compat = os.path.join(a.corpus_root, 'ffmpeg_compat.h')
    if os.path.isdir(ff_dir) and os.path.exists(ff_compat):
        src = os.path.join(ff_dir, 'libavdevice', 'v4l2.c')
        if not os.path.exists(src):
            bad.append('ffmpeg 缺文件 libavdevice/v4l2.c')
        else:
            rc, out = compile_file(cc, src, ff_compat, os.path.join(w, 'ffmpeg_v4l2.o'),
                                   ['-D', '_WIN32=1', '-D', 'HAVE_AV_CONFIG_H=1'], w)
            if rc != 0 or 'A6116' in out:
                bad.append('ffmpeg/libavdevice/v4l2.c rc=%d %s' % (rc, out.strip().replace('\n', ' ')[:160]))
            else:
                print('[corpus] ffmpeg %-29s PASS（D1 A6116 #endif 注释）' % 'libavdevice/v4l2.c')
    else:
        print('[SKIP] ffmpeg 语料未就绪（%s / %s）' % (ff_dir, ff_compat))

    if os.path.isdir(a.corpus_root):
        print('[corpus] corpus13 根就绪: %s' % a.corpus_root)
    else:
        print('[SKIP] corpus13 根未就绪: %s（CI runner 无本机语料目录）' % a.corpus_root)

    if bad:
        for b in bad:
            print('[RED] ' + b)
        print('== CI 真实语料判据: RED（%d 项）==' % len(bad))
        return 1
    print('== CI 真实语料判据: PASS（lua 编译+运行；openssl/ffmpeg 就绪抽样；缺则显式 SKIP）==')
    return 0


if __name__ == '__main__':
    sys.exit(main())
