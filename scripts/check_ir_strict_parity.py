#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""check_ir_strict_parity.py —— IR 等价**严格**判据（一等闸；不容忍任何放行分支）

与 check_ir_byte_parity.py 的区别（那一个是宽松口径，本脚本与之并存、各司其职）：
    * 那个只比语料 `.o` 的 SHA；本脚本直接编**主源**并比对
    * 那个不看反汇编；本脚本对 `.text` 逐函数逐指令比较，**跳转/RIP 相对位移一律照比**
    * 那个不看重定位；本脚本按 (偏移, 目标符号) 比对多重集，并检测「同偏移多符号」

本脚本**明确不做**的事（用 grep 可核，接受审计）：
    * 不把操作数归一化成 `I`
    * 不对 `call/j*/loop*` 只比助记符
    * 不只比 `.text` 而不比 `.o` 字节
    * 不跳过重定位表

判据（全部必须满足才算 PASS）：
    1) 两路 `.o` 文件大小相等
    2) 两路 `.o` SHA256 相等
    3) 两路 `.o` 逐字节相同
    4) `.text` 逐函数逐指令（含跳转位移）差异函数 = 0，且两段 rawsize 相等
    5) `.text` 重定位按 (偏移, 符号名) 多重集相等，且无「同偏移多符号」

用法：
    python scripts\\check_ir_strict_parity.py
    python scripts\\check_ir_strict_parity.py --cc qcc_zh_v2.exe --src srclib_jiayan/qcc_zh.jy
退出码：0 = 全等；1 = 有差异；2 = 环境未就绪
"""
from qcc_codegen import ENV_VAR as _QCGEN
import argparse
import hashlib
import os
import struct
import subprocess
import sys
import tempfile
from collections import Counter

sys.stdout.reconfigure(encoding='utf-8', errors='replace')

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_SRC = os.path.join('srclib_jiayan', 'qcc_zh.jy')


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def build(exe, src, out):
    env = dict(os.environ)
    env[_QCGEN] = '' if out.endswith('.legacy.o') else 'ir'
    rt = os.path.join(ROOT, 'srclib', 'qcc_rt.c')
    if os.path.exists(rt):
        env['QCC_RT_PATH'] = rt
    p = subprocess.run([exe, src, '-c', '-o', out], capture_output=True, text=True,
                       encoding='utf-8', errors='replace', env=env)
    return p.returncode, (p.stdout or '') + (p.stderr or '')


def coff(path):
    """返回 (节列表, 符号名列表, 符号位置/类型/节, 文件字节)。"""
    b = open(path, 'rb').read()
    mach, nsec, tds, symptr, nsym, optsz, chars = struct.unpack_from('<HHIIIHH', b, 0)
    str_off = symptr + nsym * 18
    strsz = struct.unpack_from('<I', b, str_off)[0] if str_off + 4 <= len(b) else 0
    st = b[str_off:str_off + strsz]
    names, vals = [], []
    for i in range(nsym):
        e = symptr + i * 18
        raw = b[e:e + 18]
        if raw[:4] == b'\x00\x00\x00\x00':
            off = struct.unpack_from('<I', raw, 4)[0]
            nm = st[off:].split(b'\x00')[0]
        else:
            nm = raw[:8].rstrip(b'\x00')
        val, secno, typ, sclass, naux = struct.unpack_from('<IhHBB', raw, 8)
        names.append(nm.decode('utf-8', 'replace'))
        vals.append((val, secno, typ))
    secs = []
    off = 20 + optsz
    for i in range(nsec):
        e = off + i * 40
        nm = b[e:e + 8].rstrip(b'\x00').decode('latin1')
        vsz, va, rawsz, praw, preloc, pline, nrel, nline, ch = struct.unpack_from('<IIIIIIHHI', b, e + 8)
        secs.append(dict(name=nm, raw=rawsz, praw=praw, preloc=preloc, nrel=nrel, ch=ch))
    return secs, names, vals, b


def text_relocs(path):
    secs, names, vals, b = coff(path)
    for s in secs:
        if s['name'] != '.text':
            continue
        real, start = s['nrel'], s['preloc']
        if s['nrel'] == 0xFFFF:
            real = struct.unpack_from('<I', b, s['preloc'])[0]
            start = s['preloc'] + 10
        rows = []
        for k in range(real):
            rva, rsym, rtyp = struct.unpack_from('<IIH', b, start + k * 10)
            rows.append((rva, names[rsym] if rsym < len(names) else '?%d' % rsym))
        return rows, s['raw']
    return [], 0


def func_spans(path):
    """返回 [(函数名, 代码字节)]，按符号表 sec=1 且 typ&0x20。"""
    from capstone import Cs, CS_ARCH_X86, CS_MODE_64
    secs, names, vals, b = coff(path)
    md = Cs(CS_ARCH_X86, CS_MODE_64)
    txt = next(s for s in secs if s['name'] == '.text')
    code = b[txt['praw']:txt['praw'] + txt['raw']]
    fns = sorted((v[0], names[i]) for i, v in enumerate(vals)
                 if v[1] == 1 and (v[2] & 0x20))
    out = []
    for idx, (va, nm) in enumerate(fns):
        end = fns[idx + 1][0] if idx + 1 < len(fns) else len(code)
        out.append((va, nm, code[va:end]))
    return out, md


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(ROOT, 'qcc_zh_v2.exe'))
    ap.add_argument('--src', default=DEFAULT_SRC)
    ap.add_argument('--json', default=None)
    a = ap.parse_args()

    exe = a.cc if os.path.isabs(a.cc) else os.path.join(ROOT, a.cc)
    src = a.src if os.path.isabs(a.src) else os.path.join(ROOT, a.src)
    if not os.path.exists(exe):
        print('[环境] 找不到编译器: %s' % exe)
        return 2
    if not os.path.exists(src):
        print('[环境] 找不到源码: %s' % src)
        return 2

    tmp = tempfile.mkdtemp(prefix='irstrict_', dir=os.environ.get('TEMP'))
    lo = os.path.join(tmp, 'a.legacy.o')
    io_ = os.path.join(tmp, 'b.ir.o')
    lrc, lout = build(exe, src, lo)
    irc, iout = build(exe, src, io_)
    if lrc != 0 or irc != 0:
        print('[环境] 编译失败 legacy rc=%d / ir rc=%d' % (lrc, irc))
        print(lout[-600:])
        print(iout[-600:])
        return 2

    fails = []

    # 1) 大小
    sl, si = os.path.getsize(lo), os.path.getsize(io_)
    ok_size = (sl == si)
    print('[1] .o size      legacy=%d ir=%d  %s' % (sl, si, 'SAME' if ok_size else 'DIFF'))
    if not ok_size:
        fails.append('size')

    # 2) SHA256
    hl, hi = sha256(lo), sha256(io_)
    ok_sha = (hl == hi)
    print('[2] .o SHA256    legacy=%s ir=%s  %s' % (hl[:16], hi[:16], 'SAME' if ok_sha else 'DIFF'))
    if not ok_sha:
        fails.append('sha')

    # 3) 逐字节
    bl = open(lo, 'rb').read()
    bi = open(io_, 'rb').read()
    diff = [k for k in range(min(len(bl), len(bi))) if bl[k] != bi[k]]
    ok_bytes = (len(bl) == len(bi) and not diff)
    print('[3] .o bytes     差异字节=%d 首差=%s  %s'
          % (len(diff), ('%#x' % diff[0]) if diff else '-', 'SAME' if ok_bytes else 'DIFF'))
    if not ok_bytes:
        fails.append('bytes')

    # 4) .text **整段**逐指令（含跳转位移；不做函数切分，避免漏掉非函数区）
    from capstone import Cs, CS_ARCH_X86, CS_MODE_64
    md = Cs(CS_ARCH_X86, CS_MODE_64)
    sl_, _, _, bl2 = coff(lo)
    si_, _, _, bi2 = coff(io_)
    tl = next(s for s in sl_ if s['name'] == '.text')
    ti = next(s for s in si_ if s['name'] == '.text')
    cl = bl2[tl['praw']:tl['praw'] + tl['raw']]
    ci = bi2[ti['praw']:ti['praw'] + ti['raw']]
    tdiff = sum(1 for k in range(min(len(cl), len(ci))) if cl[k] != ci[k])
    il = [i.mnemonic + ' ' + i.op_str for i in md.disasm(cl, 0)]
    ii = [i.mnemonic + ' ' + i.op_str for i in md.disasm(ci, 0)]
    n = min(len(il), len(ii))
    m = 0
    while m < n and il[m] == ii[m]:
        m += 1
    tbad = sum(1 for k in range(n) if il[k] != ii[k]) + abs(len(il) - len(ii))
    ok_text = (len(cl) == len(ci) and tdiff == 0 and tbad == 0)
    print('[4] .text 整段  差异字节=%-6d 不同指令=%-6d / %-6d 首差 idx=%-6d rawsize %d/%d  %s'
          % (tdiff, tbad, n, m, len(cl), len(ci), 'SAME' if ok_text else 'DIFF'))
    if not ok_text:
        print('      A[%d]: %s' % (m, il[m] if m < len(il) else '<end>'))
        print('      B[%d]: %s' % (m, ii[m] if m < len(ii) else '<end>'))
    if not ok_text:
        fails.append('text')

    # 5) .text 重定位 (偏移, 符号)
    ra, _ = text_relocs(lo)
    rb, _ = text_relocs(io_)
    ca, cb = Counter(ra), Counter(rb)
    only_a = ca - cb
    only_b = cb - ca
    offa = {}
    for off, nm in ra:
        offa.setdefault(off, set()).add(nm)
    multi = {o: sorted(v) for o, v in offa.items() if len(v) > 1}
    ok_rel = (not only_a) and (not only_b) and (not multi) and (len(ra) == len(rb))
    print('[5] .text 重定位   legacy=%d ir=%d  仅legacy=%d 仅ir=%d 同偏移多符号=%d  %s'
          % (len(ra), len(rb), sum(only_a.values()), sum(only_b.values()),
             len(multi), 'SAME' if ok_rel else 'DIFF'))
    for (off, nm), c in list(only_a.items())[:5]:
        print('      仅legacy: %-9d %s ×%d' % (off, nm, c))
    for (off, nm), c in list(only_b.items())[:5]:
        print('      仅ir    : %-9d %s ×%d' % (off, nm, c))
    for o in list(multi)[:3]:
        print('      同偏移  : %-9d %s' % (o, multi[o][:6]))
    if not ok_rel:
        fails.append('reloc')

    print('')
    print('VERDICT: %s   差异项=%s' % ('PASS' if not fails else 'FAIL',
                                   ','.join(fails) if fails else '-'))
    if a.json:
        import json
        json.dump(dict(size=[sl, si], sha=[hl, hi], diff_bytes=len(diff),
                       text_diff_bytes=tdiff, text_ins=[len(il), len(ii)], text_first=m,
                       rawsize=[len(cl), len(ci)],
                       reloc=[len(ra), len(rb)], multi_off=len(multi),
                       fails=fails),
                  open(a.json, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    return 0 if not fails else 1


if __name__ == '__main__':
    sys.exit(main())
