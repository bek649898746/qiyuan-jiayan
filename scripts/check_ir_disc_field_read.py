# -*- coding: utf-8 -*-
"""check_ir_disc_field_read.py —— 判别 字段 `.tag` / 类型化载荷 `.字段` 经「结构指针 + 变量下标」读取的 IR↔legacy 判据
（2026-12-27 虾米 · 根治回归锚；对应 skeptic discbug / discbug4 探针）

病灶（修复前）：`p[序].变可空.tag`（p 为 录*，序 变量）IR 产出 `lea -帧(%rbp)` 而非 `mov`：
  态27「表达式基地址链」的 基是下标(态13) 分支在 地址口径 `IR址要 != 0` 下调用 `IR发节点(基指针)`，
  值引用读分支见 `免解[节] && IR址要 != 0` → 发 `取帧址`(lea) 而非 取值(mov) ⟹ 把槽地址当指针
  ⟹ 后续 +0xb0 / 按宽载读垃圾（legacy 1 / IR 0）。同形还包括：
  - 静态指针（`静 录 *变量表;`）下标 + 判别 .tag / 载荷字段；
  - `就绪态.tag == 初始化态_未初始`（编译器自身 就绪未查 同形直读）；
  - 载荷字段（判别 带类型化载荷 `有项(整 数)` 的 `.数` / `.p0`）读。

判据（三种编法 × 运行结果）：
  legacy（qcc_codegen.ENV_VAR=legacy）、IR（ENV_VAR=ir）、default（不设）三种各自编译同一 甲言 源；
  三者运行 rc 都必须 == 0，且 stdout 全等（打印各项实测值）。
  legacy 与 IR/default 任一不等或 rc≠0 → FAIL（响亮）。

用法: python scripts/check_ir_disc_field_read.py [--cc qcc_zh_seed.exe]
"""
import argparse
import os
import subprocess
import sys
import tempfile

from qcc_codegen import ENV_VAR as _QCGEN

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

SRC = r'''判别 态值 于 { 有值, 无值 };
判别 初始化态 于 { 未初始, 已初始 };
判别 载荷值 于 { 空项, 有项(整 数) };
typedef 构 { 整 甲[44]; 构 态值 变可空; 构 初始化态 就绪态; 整 尾; } 录;
typedef 构 { 整 甲[40]; 构 载荷值 项; 整 尾; } 载录;
静 录 *变量表;
静 载录 *载表;

整 读标参(常 录 *p, 整 序) { 返 (p[序].变可空.tag == 态值_无值) ? 1 : 0; }
整 读标静(整 序) { 返 (变量表[序].变可空.tag == 态值_无值) ? 1 : 0; }
整 读就参(常 录 *p, 整 序) { 返 (p[序].就绪态.tag == 初始化态_未初始) ? 1 : 0; }
整 读就静(整 序) { 返 (变量表[序].就绪态.tag == 初始化态_未初始) ? 1 : 0; }
整 读载参(常 载录 *p, 整 序) { 返 p[序].项.数; }
整 读载静(整 序) { 返 载表[序].项.数; }

整 主(整 首合, 整 劣) {
    变量表 = 内存分配(16 * 大小(录));
    载表 = 内存分配(16 * 大小(载录));
    变量表[3].变可空.tag = 态值_无值;
    变量表[3].就绪态.tag = 初始化态_已初始;
    变量表[3].尾 = 7;
    载表[3].项.tag = 载荷值_有项;
    载表[3].项.数 = 41;
    录 *p = 变量表;
    载录 *q = 载表;
    整 序 = 3;
    整 a = 读标参(p, 序);
    整 b = 读标静(序);
    整 c = 读就参(p, 序);
    整 d = 读就静(序);
    整 e = 读载参(q, 序);
    整 f = 读载静(序);
    格式化 "%d %d %d %d %d %d\n", a, b, c, d, e, f;
    若 (a != 1) 返 1;
    若 (b != 1) 返 2;
    若 (c != 0) 返 3;
    若 (d != 0) 返 4;
    若 (e != 41) 返 5;
    若 (f != 41) 返 6;
    返 0;
}
'''


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(ROOT, 'qcc_zh_seed.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(ROOT, a.cc)
    if not os.path.exists(cc):
        print('[环境] 找不到编译器: %s' % cc)
        return 2
    w = tempfile.mkdtemp(prefix='ir_disc_field_')
    src = os.path.join(w, 'disc_field.jy')
    open(src, 'w', encoding='utf-8', newline='\n').write(SRC)
    base = dict(os.environ)
    for k in list(base):
        if k == _QCGEN or k == 'QCC_DUMP' or k.startswith('QCC_DBG') or k in ('QCC_MEM_REPORT', 'QCC_TEST_BIN'):
            base.pop(k, None)
    rt = os.path.join(ROOT, 'srclib', 'qcc_rt.c')
    if os.path.exists(rt):
        base['QCC_RT_PATH'] = rt
    modes = [('legacy', 'legacy'), ('ir', 'ir'), ('default', None)]
    out = {}
    bad = 0
    for name, codegen in modes:
        env = dict(base)
        if codegen is not None:
            env[_QCGEN] = codegen
        exe = os.path.join(w, 'disc_%s.exe' % name)
        r = subprocess.run([cc, src, '-o', exe], cwd=ROOT, env=env, capture_output=True, timeout=300)
        if r.returncode != 0:
            print('[FAIL] 编译失败 (%s) rc=%d %s' % (name, r.returncode, (r.stderr or b'').decode('utf-8', 'replace')[-200:]))
            bad += 1
            continue
        r2 = subprocess.run([exe], capture_output=True, timeout=60)
        so = (r2.stdout or b'').decode('utf-8', 'replace').replace('\r\n', '\n').strip()
        out[name] = (r2.returncode, so)
        ok = (r2.returncode == 0 and so == '1 1 0 0 41 41')
        if not ok:
            bad += 1
        print('[%s] %-8s rc=%d out=%r' % ('PASS' if ok else 'FAIL', name, r2.returncode, so))
    if len(out) == 3 and len(set(out.values())) != 1:
        print('[FAIL] 三路运行结果不一致: %r' % (out,))
        bad += 1
    if bad == 0:
        print('== 判别字段 .tag/载荷 经指针下标变量索引读: legacy==IR==default PASS ==')
        return 0
    print('== 判别字段读 判据 FAIL (bad=%d) ==' % bad)
    return 1


if __name__ == '__main__':
    sys.exit(main())
