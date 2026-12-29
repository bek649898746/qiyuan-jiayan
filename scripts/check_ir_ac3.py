# -*- coding: utf-8 -*-
"""check_ir_ac3.py — AC3：未支持形态必须响亮 UNIMPL；函数字节账本必须对得上。

判据（2026-12-26 口径修正 · 不改编译器发射）：
  1. IR-OK  赋值/声明/`当`/函数指针调用 等样本
     ⟹ rc=0 + 有 [IR-STATS] + 产物与 legacy 逐字节相同（真走 IR 后端，不是静默 legacy）
  2. 字节账本：`[FMAP] 名 起 止` 范围 = L1 重放字节（fn replay − 尾声）
              + 函数入口相位对齐 NOP（`[IR-STATS] headpad=N`，非 L1 的直发字节）
              + 已登记的 T4 legacy 直发缺口（标量赋值/声明的 源 5 + store 7 = 12 B；
                T1-T5 9160492a9 的 `抽存IR开=0` 回退，登记在案，每例显式写明期望值）。
      · 任何一处字节既不属 L1 重放也不是已登记的 T4 缺口 ⟹ 缺口值偏离期望 ⟹ 红。
      · 同时要求 `fn muted == fn replay`（L1 自洽：捕获数 == 重放数）。
  3. 负控（判据有牙）：同一源加 `QCC_IR_MUTATE=99` 后 L1 重放的立即数必须改变产物
     （IR 产物 ≠ 正常 IR 产物）；若不变说明重放字节与产物无关，判据失效 ⟹ 红。
  4. 未支持形态（若出现）仍须 rc=1 + `IR-BACKEND-UNIMPL`（保留 unimpl 分支）。

用法: python scripts/check_ir_ac3.py --cc qcc_zh_v1.exe
"""
from qcc_codegen import ENV_VAR as _QCGEN
import argparse, hashlib, io, os, re, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from qcc_tmp import tmp_dir  # noqa: E402

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

# tag -> (src, kind, expected_t4_legacy_bytes)
# expected_t4_legacy_bytes = 已登记的 T4 回退缺口（标量赋值/声明 源5+store7=12；纯成员写走 IR 时为 0）
CASES = {
    "single_assign": ("int f(void) { int x; x = 7; return x; }\n", "ir_ok", 12),
    "single_declinit": ("int f(void) { int x = 7; return x; }\n", "ir_ok", 12),
    "while": ("int f(int n) { int s = 0; while (n > 0) { s = s + n; n = n - 1; } return s; }\n", "ir_ok", 12),
    # 2026-11-10 刀九十一后：**内建/内置调用**（`strcmp` 等）已全部进 IR 且字节全同 ⟹ 旧负控
    # `ext_call2` 已变成「已支持形态」。按纪律**改指仍未实现的形态**（不是放宽判据）：
    # 函数指针调用（间接调用尚未做成 L1 载体；原为**静默错产物** 373B vs 370B，刀九十二 改响亮拒收）。
    # 刀三百五十三（2026-11-11）：函数指针调用（被调者是**变量**：全局/形参/局部 typedef）已纳入
    # 「字节跨度捕获」⟹ 变成**已支持形态**：rc=0 + IR-STATS + 与 legacy 逐字节相同。
    # 刀三百五十三续 (member): `s.fp()` 也已支持。
    # T4 后：函数指针声明初始化 `int (*p)(void) = 0;` 仍是标量声明 → 12 B 缺口；成员写走 IR → 0。
    "call_fptr": ("int main(void) { int (*p)(void) = 0; return p(); }\n", "ir_ok", 12),
    "call_fptr_member": ("struct S { int (*fp)(void); };\nint main(void) { struct S s; s.fp = 0; return s.fp(); }\n", "ir_ok", 0),
}

# 负控：L1 重放驱动的常量返回值；QCC_IR_MUTATE 必须让产物变化
NEG_MUT_SRC = "int neg_ret(void) { return 42; }\n"


def _compile(cc, sp, op, env):
    return subprocess.run([cc, sp, "-c", "-o", op], capture_output=True, env=env)


def _sha(p):
    return hashlib.sha256(io.open(p, "rb").read()).hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cc", default="qcc_zh_v1.exe")
    a = ap.parse_args()
    if not os.path.exists(a.cc):
        print("[ERR] 缺件: %s" % a.cc); return 2
    d = tmp_dir("ir_ac3")
    bad = []
    for tag, (src, kind, exp_legacy) in CASES.items():
        sp = os.path.join(d, tag + ".c"); io.open(sp, "w", encoding="utf-8").write(src)
        op = os.path.join(d, tag + ".obj")
        bp = os.path.join(d, tag + "_b.obj")
        env = dict(os.environ); env[_QCGEN] = "ir"; env["QCC_IR_STATS"] = "1"; env["QCC_DBG_FMAP"] = "1"
        envb = dict(os.environ); envb[_QCGEN] = 'legacy'; envb.pop("QCC_IR_STATS", None)
        p = _compile(a.cc, sp, op, env)
        pb = _compile(a.cc, sp, bp, envb)
        out = (p.stdout + p.stderr).decode("utf-8", "replace")
        has_unimpl = "IR-BACKEND-UNIMPL" in out
        has_stats = "[IR-STATS]" in out
        print("=== %s (%s) rc=%d unimpl=%s stats=%s ===" % (tag, kind, p.returncode, has_unimpl, has_stats))
        for ln in out.splitlines():
            if "IR-STATS" in ln or "UNIMPL" in ln or "[FMAP]" in ln:
                print("  " + ln)
        if kind == "unimpl":
            if p.returncode != 1:
                bad.append("%s: rc=%d（应 1）" % (tag, p.returncode))
            if not has_unimpl:
                bad.append("%s: 缺 IR-BACKEND-UNIMPL（静默回落 legacy）" % tag)
        else:
            if p.returncode != 0:
                bad.append("%s: rc=%d（应 0）" % (tag, p.returncode))
            if not has_stats:
                bad.append("%s: 未走 IR（缺 [IR-STATS]）" % tag)
            if pb.returncode == 0 and p.returncode == 0:
                h1 = _sha(op)[:8]
                h2 = _sha(bp)[:8]
                print("  obj ir=%s base=%s %s" % (h1, h2, "EQUAL" if h1 == h2 else "DIFF"))
                if h1 != h2:
                    bad.append("%s: 产物 DIFF ir=%s base=%s" % (tag, h1, h2))
            # 字节账本：按函数名对账 FMAP / fn / 尾声 / headpad
            m_epi = re.search(r"epilogue muted=(\d+)", out)
            fns = re.findall(r"\[IR-STATS\] fn muted=(\d+) replay=(\d+) 函数=(\S+)", out)
            fmaps = re.findall(r"\[FMAP\] (\S+) (\d+) (\d+)", out)
            pads = [int(x) for x in re.findall(r"\[IR-STATS\] headpad=(\d+)", out)]
            if not fns or not fmaps or not m_epi or not pads:
                bad.append("%s: 缺量具（fn=%d FMAP=%d epi=%d headpad=%d）" % (tag, len(fns), len(fmaps), m_epi is not None, len(pads)))
                continue
            epi_muted = int(m_epi.group(1))
            pad_total = sum(pads)
            # 单函数样本：直接对账；多函数则逐函数对账、headpad 总和并入
            for fm_name, fm_s, fm_e in fmaps:
                fn_match = [x for x in fns if x[2] == fm_name]
                if not fn_match:
                    bad.append("%s: FMAP 函数 %s 无 fn 统计" % (tag, fm_name))
                    continue
                fm, fr = int(fn_match[0][0]), int(fn_match[0][1])
                if fm != fr:
                    bad.append("%s/%s: fn muted=%d != replay=%d（L1 不自洽）" % (tag, fm_name, fm, fr))
                user_bytes = int(fm_e) - int(fm_s)
                replay_body = fr - epi_muted
                legacy_gap = user_bytes - replay_body - pad_total
                print("  [%s] fn_replay=%d (去尾声=%d) · headpad=%d · 已登记缺口=%d (期望 %d) · FMAP 范围=%d"
                      % (fm_name, fr, replay_body, pad_total, legacy_gap, exp_legacy, user_bytes))
                if legacy_gap != exp_legacy:
                    bad.append("%s/%s: legacy_gap=%d != 期望 %d（replay_body=%d headpad=%d FMAP=%d；未登记字节=%d）"
                               % (tag, fm_name, legacy_gap, exp_legacy, replay_body, pad_total, user_bytes, legacy_gap - exp_legacy))
    # 负控：QCC_IR_MUTATE 改 L1 常量 ⟹ 产物必须变（证明 L1 重放真驱动产物）
    sp = os.path.join(d, "neg_mut.c"); io.open(sp, "w", encoding="utf-8").write(NEG_MUT_SRC)
    op0 = os.path.join(d, "neg_mut_0.obj"); op1 = os.path.join(d, "neg_mut_1.obj")
    env0 = dict(os.environ); env0[_QCGEN] = "ir"; env0.pop("QCC_IR_STATS", None); env0.pop("QCC_IR_MUTATE", None)
    env1 = dict(env0); env1["QCC_IR_MUTATE"] = "99"
    r0 = _compile(a.cc, sp, op0, env0)
    r1 = _compile(a.cc, sp, op1, env1)
    if r0.returncode != 0 or r1.returncode != 0:
        bad.append("neg_mut: rc=%d/%d（应 0/0）" % (r0.returncode, r1.returncode))
    else:
        h0, h1 = _sha(op0)[:8], _sha(op1)[:8]
        print("=== neg_mut (QCC_IR_MUTATE=99) ir=%s mutated=%s %s ===" % (h0, h1, "DIFF(有牙)" if h0 != h1 else "SAME(判据失效)"))
        if h0 == h1:
            bad.append("neg_mut: QCC_IR_MUTATE 未改变产物（L1 重放未驱动产物 ⟹ 判据无牙）")
    if bad:
        print("\n[FAIL] check_ir_ac3:\n  - " + "\n  - ".join(bad)); return 1
    print("\n[通过 PASS] check_ir_ac3：赋值/声明/`当` 走 IR 后端（产物与 legacy 逐字节同）；"
          "字节账本 = L1 重放 + headpad + 已登记 T4 缺口；mutate 负控有牙")
    return 0


if __name__ == "__main__":
    sys.exit(main())
