# -*- coding: utf-8 -*-
"""gen_semantics.py — @SEM 语义真源生成器（G2.1 · 2026-12-20 · 虾米）

唯一真源 = srclib_jiayan/qcc_zh.jy 头部注释块里的 @SEM 行（一处可写）。
本脚本只读主源，按 @SEM 的值生成各落点的受控块（GEN:SEM:<key>:BEGIN/END）。
落点块只是派生物，由 check_semantics_drift.py 校验（漂移即红）；不做第二份真源。

用法:
  python -X utf8 scripts/gen_semantics.py                    # 打印将生成的块
  python -X utf8 scripts/gen_semantics.py --write            # 回写施工线落点
  python -X utf8 scripts/gen_semantics.py --write --publish D:\\qcc_tmp\\_pub_wt
"""
import argparse
import io
import os
import re
import sys

sys.stdout.reconfigure(encoding='utf-8')

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SOURCE_REL = 'srclib_jiayan/qcc_zh.jy'

# @SEM key = value # reason
SEM_LINE_RE = re.compile(
    r'^[ \t]*@SEM[ \t]+([A-Za-z_][A-Za-z0-9_]*)[ \t]*=[ \t]*([^\s#]+)[ \t]*(?:#[ \t]*(.*))?$'
)


def parse_sem_text(text):
    """解析主源文本里的 @SEM 声明（返回 {key: {'value','reason','line'}}）。重复 key 抛错。"""
    out = {}
    for lineno, line in enumerate(text.splitlines(), 1):
        if '@SEM' not in line:
            continue
        m = SEM_LINE_RE.match(line)
        if not m:
            continue
        key, val, why = m.group(1), m.group(2), (m.group(3) or '').strip()
        if key in out:
            raise ValueError('SEM_DUP key=%s lines=%d,%d' % (key, out[key]['line'], lineno))
        out[key] = {'value': val, 'reason': why, 'line': lineno}
    return out


def parse_source(root=ROOT):
    p = os.path.join(root, SOURCE_REL)
    return parse_sem_text(io.open(p, encoding='utf-8').read())


def _bits(v):
    try:
        return str(int(v) * 8)
    except Exception:
        return '?'


def render_block(rel, bid, sem):
    """返回 (rel, bid) 对应的生成块正文（不含 BEGIN/END 行）。值非法时返回 !!UNSUPPORTED!! 让闸红。"""
    def g(k):
        return sem.get(k, {}).get('value', '?')

    base = os.path.basename(rel).lower()
    if base == 'regress_union.c':
        if bid == 'char_signedness':
            v = g('char_signedness')
            if v == 'signed':
                return ('    if ((unsigned char)gu.c[0] != 0xDD) return 4;\n'
                        '    if (gu.c[0] >= 0) return 6; /* 裸 char 必须读成 -35：@SEM char_signedness = signed */')
            if v == 'unsigned':
                return ('    if (gu.c[0] != 0xDD) return 4; /* @SEM char_signedness = unsigned */')
            return '    /* !!UNSUPPORTED char_signedness=%s!! */' % v
        return None

    # Markdown 落点（SUPPORT_MATRIX.md）
    if bid == 'char_signedness':
        v = g('char_signedness')
        if v == 'signed':
            return ('| `char` | ✅ | **有符号**（按 x86 gcc 惯例：C11 6.2.5p15 实现定义；'
                    '需无符号请显式写 `unsigned char` / `无符号 字`）|')
        if v == 'unsigned':
            return ('| `char` | ✅ | **无符号**（C11 6.2.5p15 实现定义；甲言惯例 ≡ gcc -funsigned-char；'
                    '需有符号请显式写 `signed char`）|')
        return '| `char` | ? | !!UNSUPPORTED char_signedness=%s!! |' % v
    if bid == 'char_signedness_limits':
        v = g('char_signedness')
        if v == 'signed':
            return ('| char 符号性 | **有符号**，与 x86 gcc 一致（C11 6.2.5p15 实现定义；'
                    '显式无符号请写 `unsigned char` / `无符号 字`）|')
        if v == 'unsigned':
            return '| char 符号性 | **无符号**（C11 6.2.5p15 实现定义；≡ gcc -funsigned-char）|'
        return '| char 符号性 | !!UNSUPPORTED %s!! |' % v
    if bid == 'pointer_width':
        v = g('pointer_width')
        return ('| `pointer` | ✅ | %s 位（pointer_width=%s），p_esz 元素缩放'
                '（char 1/short 2/int 4/ll 8/struct 大小）|' % (_bits(v), v))
    if bid == 'int_width':
        v = g('int_width')
        return '| `int` | ✅ | %s 位（int_width=%s）|' % (_bits(v), v)
    if bid == 'volatile':
        return ('| `volatile` | ⚠️ | 语法接受；函数含 `易失`/`volatile`/`__volatile__` ⇒ 主源发 '
                '`; @QCCSKIP guard`，`opt_zh` 整函数跳过（volatile = %s）⟹ 访问必然真实发生；'
                '无内存屏障/无原子语义（多线程 MMIO 场景需自行处理）|' % g('volatile'))
    if bid == 'restrict':
        v = g('restrict')
        if v == 'ignore':
            return ('| `restrict` | ✅ | 语法接受，按普通指针处理（restrict = %s；'
                    '暂无别名分析，不据此优化，语义正确）|' % v)
        if v == 'alias':
            return ('| `restrict` | ✅ | 仅 `-O2` 且 AA 位(4096) 开时，restrict 形参指针按 C99 6.7.3.1 '
                    '承诺互不别名（restrict = %s；据此精化 中端 AA 对象写/CSE；-O1/-O0/--no-mid-aa 不据此优化；'
                    '限参表满/取址逃逸 fail-closed）|' % v)
        return '| `restrict` | ? | !!UNSUPPORTED restrict=%s!! |' % v
    if bid == 'atomic':
        return ('| `_Atomic` | ⚠️ | 语法接受；函数含 `_Atomic`/`原子` ⇒ 同走 `; @QCCSKIP guard` '
                '整函数跳过（atomic = %s）；单线程语义正确，无内存屏障/无原子语义'
                '（多线程同步需自行处理）|' % g('atomic'))
    if bid == 'volatile_atomic_limits':
        return ('| `volatile`/`_Atomic` | 语法接受；含此二词的函数整函数跳过 `opt_zh`'
                '（G1.3 `@QCCSKIP guard`）；无内存屏障/无原子语义（单线程下行为正确）|')
    return None


def _is_md(rel):
    return rel.lower().endswith('.md')


def marker(bid, which, rel):
    return ('<!-- GEN:SEM:%s:%s -->' % (bid, which)) if _is_md(rel) else ('// GEN:SEM:%s:%s' % (bid, which))


def find_block(text, bid):
    """返回 (begin_idx, end_idx) 行下标（0-based，含 marker 行）。找不到返回 None。"""
    lines = text.splitlines()
    b = e = None
    for i, line in enumerate(lines):
        if ('GEN:SEM:%s:BEGIN' % bid) in line and b is None:
            b = i
        elif ('GEN:SEM:%s:END' % bid) in line and b is not None:
            e = i
            break
    if b is None or e is None or e <= b:
        return None
    return (b, e, lines)


def read_block(file_text, bid):
    r = find_block(file_text, bid)
    if not r:
        return None
    b, e, lines = r
    return '\n'.join(lines[b + 1:e])


def write_block_in_text(file_text, bid, content):
    r = find_block(file_text, bid)
    if not r:
        raise ValueError('block not found: %s' % bid)
    b, e, lines = r
    new = lines[:b + 1] + content.splitlines() + lines[e:]
    return '\n'.join(new) + ('\n' if file_text.endswith('\n') else '')


def write_blocks(root, sem, rel_list, publish_dir=None):
    """把生成块回写到施工线文件；publish_dir 给出时同时回写 publish 的 SUPPORT_MATRIX.md。"""
    changed = []
    for rel in rel_list:
        p = os.path.join(root, rel)
        text = io.open(p, encoding='utf-8').read()
        if rel == 'SUPPORT_MATRIX.md' and publish_dir:
            pub = os.path.join(publish_dir, rel)
            if os.path.exists(pub):
                pt = io.open(pub, encoding='utf-8').read()
                for bid in ('char_signedness', 'char_signedness_limits'):
                    c = render_block(rel, bid, sem)
                    if c is not None and find_block(pt, bid):
                        pt = write_block_in_text(pt, bid, c)
                io.open(pub, 'w', encoding='utf-8', newline='\n').write(pt)
                changed.append('publish:' + rel)
        new = text
        for m in re.finditer(r'GEN:SEM:([A-Za-z0-9_]+):BEGIN', text):
            bid = m.group(1)
            c = render_block(rel, bid, sem)
            if c is not None and read_block(new, bid) != c:
                new = write_block_in_text(new, bid, c)
        if new != text:
            io.open(p, 'w', encoding='utf-8', newline='\n').write(new)
            changed.append(rel)
    return changed


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--write', action='store_true')
    ap.add_argument('--publish', default=None)
    args = ap.parse_args(argv)
    sem = parse_source()
    files = ('SUPPORT_MATRIX.md', 'tests/qcc/regress_union.c')
    if args.write:
        ch = write_blocks(ROOT, sem, files, publish_dir=args.publish)
        print('GEN_SEMANTICS wrote:', ','.join(ch) if ch else '(no change)')
    else:
        for rel in files:
            print('== %s ==' % rel)
            for m in re.finditer(r'GEN:SEM:([A-Za-z0-9_]+):BEGIN', io.open(os.path.join(ROOT, rel), encoding='utf-8').read()):
                bid = m.group(1)
                print('-- block %s --' % bid)
                print(render_block(rel, bid, sem))
    return 0


if __name__ == '__main__':
    sys.exit(main())
