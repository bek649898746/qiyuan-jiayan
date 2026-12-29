# -*- coding: utf-8 -*-
"""判据：嵌套成员写的地址探测不落字节（刀2343）

病灶（legacy 真错码，_t/t81.c、_t/t81b.c；sqlite3.c multiSelectByMerge 首差 0x1d07a0）：
- `pOrderBy->a[nOrderBy++].u.x.iOrderByCol = (unsigned short)i;` 的嵌套成员写分支在 legacy 中
  先 `内存地址(微码)` 发射一整条地址链（结果只用于取 域尺寸/构序出，字节丢弃），
  随后 `码生成(RHS)`，再 `内存地址(微码)` 真发射一次地址链 ⟹ `nOrderBy++` 被执行两次
  （gcc 金标准只一次：_t/t81b.c gcc `2 7`，旧 legacy `3 0`）。
- IR 侧原靠 `内块印[]` 捕获探测段 + 态22 探22 计数在重放期复刻这一段（与 legacy 同错）。

修法：探测改 `静默发=1 + 探深++`（与刀2266 成员读探测同法），不捕获、不置探22计数；
legacy 与 IR 都只保留真实发射的那一次地址链。

同刀第二项根治（legacy 真错码，写路径兜底门）：
- `数组[i].字段 = 表达式` 分支（L39882）的 `序七` 兜底门原为 `基构序 < 0`，中段指针字段
  （`p->pSrc->a[0].pSTab = pTab;`：p->pSrc / a 均指针字段）链走 字段类型序直 返 -1 ⟹
  域偏移一 仍 -1 但 基构序 >= 0 门已关 ⟹ 整段写静默丢弃（sqlite3WindowRewrite）。
  修法：门改 `域偏移一 < 0`（与读路径刀2274 同口径）⟹ legacy 恢复发射，与 IR 态22 一致。

判据：
  1. `_t/t81.c` legacy/IR `.o` 逐字节一致（且指令里 `nOrderBy++` 仅一次）；
  1b. `_t/t108.c`（p->pSrc->a[0].pSTab = pTab;）legacy/IR `.o` 逐字节一致；
  2. `_t/t81b.c` legacy 与 IR 编出的 exe 运行输出 `2 7`（gcc 金标准）；
  3. sqlite `sqlite3.c` legacy/IR `.o` 逐字节一致（整文件 SAME）。
"""
from qcc_codegen import ENV_VAR as _QCGEN
import argparse
import hashlib
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
C = r'D:\qiyuan_home\corpus'
SQLROOT = os.path.join(C, 'sqlite-amalgamation-3530400', 'sqlite-amalgamation-3530400')
SQLFLAGS = ['-I', SQLROOT, '-D', 'SQLITE_OMIT_LOAD_EXTENSION=1', '-D', 'SQLITE_OMIT_DEPRECATED=1']


def run_cc(cc, src, out, flags, env):
    return subprocess.run([cc, src] + out + flags, capture_output=True, env=env)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(ROOT, 'qcc_zh_v2.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(ROOT, a.cc)
    if not os.path.exists(cc):
        print('[失败] 找不到编译器: %s' % cc)
        return 2
    out = os.path.join(ROOT, '_t', '_crit_nested_member_probe_silent')
    os.makedirs(out, exist_ok=True)
    base = dict(os.environ)
    base[_QCGEN] = 'legacy'
    base['QCC_RT_PATH'] = os.path.join(ROOT, 'srclib', 'qcc_rt.c')
    for k in [k for k in base if k.startswith('QCC_DBG') or k == 'QCC_DUMP']:
        base.pop(k, None)
    ir = dict(base)
    ir[_QCGEN] = 'ir'
    bad = 0

    # 1. t81.c .o 逐字节一致
    t81 = os.path.join(ROOT, '_t', 't81.c')
    l1, l2 = os.path.join(out, 't81.l.o'), os.path.join(out, 't81.i.o')
    r1 = subprocess.run([cc, t81, '-c', '-o', l1], capture_output=True, env=base)
    r2 = subprocess.run([cc, t81, '-c', '-o', l2], capture_output=True, env=ir)
    if r1.returncode or r2.returncode:
        print('[FAIL] t81.c 编译失败 rc=%d/%d' % (r1.returncode, r2.returncode))
        bad = 1
    else:
        b1, b2 = open(l1, 'rb').read(), open(l2, 'rb').read()
        if b1 == b2:
            print('[PASS] t81.c .o 整文件一致 (%d B, %s)' % (len(b1), hashlib.sha256(b1).hexdigest()[:8]))
        else:
            print('[FAIL] t81.c .o 不一致 legacy %d B (%s) / IR %d B (%s)' % (
                len(b1), hashlib.sha256(b1).hexdigest()[:8],
                len(b2), hashlib.sha256(b2).hexdigest()[:8]))
            bad = 1

    # 1b. t108.c（p->pSrc->a[0].pSTab = pTab; 指针字段数组元素写）双路 .o 逐字节一致
    t108 = os.path.join(ROOT, '_t', 't108.c')
    l3, l4 = os.path.join(out, 't108.l.o'), os.path.join(out, 't108.i.o')
    r1 = subprocess.run([cc, t108, '-c', '-o', l3], capture_output=True, env=base)
    r2 = subprocess.run([cc, t108, '-c', '-o', l4], capture_output=True, env=ir)
    if r1.returncode or r2.returncode:
        print('[FAIL] t108.c 编译失败 rc=%d/%d' % (r1.returncode, r2.returncode))
        bad = 1
    else:
        b1, b2 = open(l3, 'rb').read(), open(l4, 'rb').read()
        if b1 == b2:
            print('[PASS] t108.c .o 整文件一致 (%d B, %s)' % (len(b1), hashlib.sha256(b1).hexdigest()[:8]))
        else:
            print('[FAIL] t108.c .o 不一致 legacy %d B (%s) / IR %d B (%s)' % (
                len(b1), hashlib.sha256(b1).hexdigest()[:8],
                len(b2), hashlib.sha256(b2).hexdigest()[:8]))
            bad = 1

    # 2. t81b.c 运行输出 2 7（gcc 金标准）
    t81b = os.path.join(ROOT, '_t', 't81b.c')
    for tag, env in (('legacy', base), ('ir', ir)):
        exe = os.path.join(out, 't81b_%s.exe' % tag)
        r = subprocess.run([cc, t81b, '-o', exe], capture_output=True, env=env)
        if r.returncode or not os.path.exists(exe):
            print('[FAIL] t81b.c (%s) 编译失败 rc=%d' % (tag, r.returncode))
            bad = 1
            continue
        rr = subprocess.run([exe], capture_output=True)
        got = rr.stdout.decode('utf-8', 'replace').strip()
        if rr.returncode == 0 and got == '2 7':
            print('[PASS] t81b.c (%s) 运行输出 `2 7`（gcc 金标准；nOrderBy++ 只执行一次，写到 arr[1]）' % tag)
        else:
            print('[FAIL] t81b.c (%s) 运行输出 `%s` rc=%d（应为 `2 7`）' % (tag, got, rr.returncode))
            bad = 1

    # 3. sqlite3.c legacy/IR .o 逐字节一致
    sql3 = os.path.join(SQLROOT, 'sqlite3.c')
    if not os.path.exists(sql3):
        print('[失败] 找不到 %s' % sql3)
        return 2
    s1, s2 = os.path.join(out, 'sqlite3.l.o'), os.path.join(out, 'sqlite3.i.o')
    r1 = subprocess.run([cc, sql3, '-c', '-o', s1] + SQLFLAGS, capture_output=True, env=base)
    r2 = subprocess.run([cc, sql3, '-c', '-o', s2] + SQLFLAGS, capture_output=True, env=ir)
    if r1.returncode or r2.returncode:
        print('[FAIL] sqlite3.c 编译失败 rc=%d/%d' % (r1.returncode, r2.returncode))
        print((r1.stderr or b'').decode('utf-8', 'replace')[-400:])
        print((r2.stderr or b'').decode('utf-8', 'replace')[-400:])
        bad = 1
    else:
        b1, b2 = open(s1, 'rb').read(), open(s2, 'rb').read()
        if b1 == b2:
            print('[PASS] sqlite3.c .o 整文件一致 (%d B, %s)' % (len(b1), hashlib.sha256(b1).hexdigest()[:8]))
        else:
            print('[FAIL] sqlite3.c .o 不一致 legacy %d B (%s) / IR %d B (%s)' % (
                len(b1), hashlib.sha256(b1).hexdigest()[:8],
                len(b2), hashlib.sha256(b2).hexdigest()[:8]))
            bad = 1
    return bad


if __name__ == '__main__':
    sys.exit(main())
