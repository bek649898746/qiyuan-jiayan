# `opt_zh` 17 类窥孔存量清点（G3.1 · 2026-12-20）

> 来源：路线 v2 G3「`opt_zh` 17 类窥孔逐条判据 + 逐条反证；volatile/atomic 守卫之前不发布 `-Opt` 产物」。
> 清点闸：`python -X utf8 scripts/check_opt_peepholes17.py`（默认静态清点；`--run --cc qcc_zh_v2.exe` 跑映射判据）。
> 对象：`srclib/opt_zh.jy`（出厂优化器，2,592 行）；17 类 = 收尾行 `优化 N 处 [...]` 的 17 个分类字段。

## 一、17 类清单（名称 / 开关 / 判据 / 反证）

| # | 类 | 独立开关 | 判据脚本（正/反证） | 当前状态（cc=3CC6421E） |
|--:|:--|:--|:--|:--|
| 1 | 栈spill | `--no-1` | `check_opt_switches.py`（8 核心，独立开关 + 全开隔离）· `check_opt_per_pass.py`（逐类隔离 + `.text` 差 == 实测缩） | PASS |
| 2 | 栈合并 | `--no-2` | 同上 | PASS |
| 3 | 抵消对 | `--no-3` | 同上 | PASS |
| 4 | 不可达（跳转/返回） | `--no-4` | `check_opt_switches.py`（用例改为「向后跳 + 紧邻返回」绕开 ④乙 抢占；G3.1 修） | PASS |
| 5 | 复制传播 | `--no-5` | 同上 | PASS |
| 6 | 跳落到下一行 | `--no-6` | 同上 | PASS |
| 7 | 帧栈存取同址 | `--no-7` | 同上 | PASS |
| 8 | 死值写覆盖 | `--no-8` | 同上 | PASS |
| 9 | 零栈调整 | `--no-9` | `check_opt_census.py`（镜像判据 × 出厂工具 9 类互证）· `check_opt_meta_consume` 真实产物 零栈调整=54 | PASS（census 覆盖；真实产物命中） |
| 10 | G-DCE | `--no-dce` | `check_opt_meta_consume.py` 用例 A（G-DCE=1 隔离；负控擦元数据=0；自报字节==.text 差）· `check_opt_real_e2e`（G-DCE=15） | PASS |
| 11 | 比较分支融合 | `--no-11` | `check_opt_meta_consume.py` 用例 D/E（弹栈=r0 互斥回归 0 命中）· 真实产物=195 | PASS |
| 12 | 算术立即融合（栈形） | 无独立开关（D6 只保留有立即数形态的 op） | `check_opt_meta_consume.py` 用例 C（f12 隔离=1，其余 0）· 弹栈=r0 负控=0 | PASS |
| 12乙 | 算术立即寄存器形态 | `--no-12b` | 真实产物端到端（`check_opt_real_e2e.py` / meta_consume ⑧）· 计数随 `--no-12b` 归零 | PASS（真实产物类；单类隔离需元数据） |
| 14 | 跨块转发 | `--no-cross` | `check_opt_real_e2e.py`（真实产物 跨块转发=31；两链运行一致）· `check_opt_lsp` 用例 H | PASS |
| 15 | 压栈回读 | `--no-13` | `check_opt_real_e2e.py` 写者保全差分（⑮ 不删写者；压栈回读=72）· `check_opt_meta_consume` 真实产物 | PASS |
| 16 | 立即缩短 | `--no-16` | `check_small_imm_guard.py`（热路径守卫：默认 vs `--no-16` 耗时 ≤5%、体积差 ≥16KB、负例旧优化器 >10%） | PASS（守卫判据；另见 census） |
| 17 | 立即直存 | `--no-17` | `check_imm_store_fold.py`（形态：存帧立32=82；语义：两链输出逐字节相同且等于期望） | PASS |

- 17 类之外的 pass（不计入 17 类）：**④乙 恒跳死区**（`--no-4b`，`check_opt_deadzone.py` PASS：-1285 B、负控 0 误删、行为一致）、**LSP 循环槽提升**（`--no-lsp`，`check_opt_lsp.py` PASS：隔离净减 + 负控 + 破损响亮 + 旁路/中途入口拒 + 真实产物 77 槽）、**⑪/⑫ 寄存器互斥回归**（`check_opt_meta_consume.py` PASS）。
- 治理：`check_opt_governance.py`（顺序约束 `--swap-pass` 拒绝、必需 pass `--no-cfg/--no-live` 拒绝、治理前后逐字节）。

## 二、清点发现（不掩盖）

1. **`check_opt_switches.py` 不可达用例被 ④乙 抢占（已修）**：原用例 `跳转 .La / 跳转 .Lb / .La:` 先被 ④乙 恒跳死区删（`[死区]` 计数），④ 计数为 0 ⟹ 假红。改为「向后跳 + 紧邻返回」（` .L0: / 跳转 .L0 / 返回`）：④乙 要求目标标号在后 ⟹ 不抢；④ 命中 `返回`。现 8/8 PASS。
2. ~~**`check_opt_class12_accounting.py` 现状 FAIL（判据口径过期，pre-existing）**~~ → **2026-12-23 (R12) 口径更新后已转 PASS**：原写「A 项 0+92==97 不守恒 / B 新旧产物字节不同」，根因是 A/B 拿「拆分前 72e5284ef」比「当前 opt_zh.jy」（中间隔了 Gate 6.x 数十个新 pass，产物必然不同）。现口径：A/B 固定**拆分提交对**（`--old-rev 72e5284ef` vs `--split-rev 6214abffb`：31 == 0+31 且产物逐字节同）；C/D 仍对**当前** opt 实测 ④/⑰ `.text` 零收益；新增 E 当前 `--no-12b` 寄存器形态归零（开关负控 >0）。单类隔离仍 PASS（`check_opt_meta_consume` 用例 C：f12 算术立即融合=1 且其余 0）。`check_opt_peepholes17 --run` 已把该判据从 NOTE 转为正式 FAIL 把关。**未放宽任何断言**。
3. **真实产物命中覆盖**：`check_opt_real_e2e`（真实 `-S` 产物）：栈spill 183 · 栈合并 134 · 抵消对 1 · 复制传播 10 · 跳落到下一行 181 · 帧栈存取同址 155 · 死值写覆盖 131 · 零栈调整 54 · 比较分支融合 195 · 跨块转发 31 · 压栈回读 72 · G-DCE 15 · LSP 75 槽；`.text` 差 12,403 == 汇编器自报缩量；两链运行 rc/stdout 相同。
4. **volatile/atomic 守卫（G1.3 已落）**：含 `易失/volatile/__volatile__/_Atomic/原子` 或 溢出检查开/空指针检查开 的函数由 qcc 发 `; @QCCSKIP guard`，`opt_zh` 整函数跳过（`check_opt_guard.py` PASS）。`-Opt`/`-OptFull` 链已于 G3.3 恢复：G3.2 根治 `-S` 文本/`asm_zh` 不同源（`文本同步()` 与 `发字节` 记账同源 + `符号扩展字节/字` 文本单点）后，`-Opt`（peep-only）两代收敛 `A1F46917`，`-OptFull`（全通道）两代收敛 `84BF0229`；三链产物 `--test` rc=0 且 51 语义锚全 PASS（证据 `_evidence/20261220_g32_asmzh_parity/`、`_evidence/20261220_g33_opt_chain/`）。

## 三、复跑

```powershell
python -X utf8 scripts\check_opt_peepholes17.py
python -X utf8 scripts\check_opt_peepholes17.py --run --cc qcc_zh_v2.exe
python -X utf8 scripts\check_opt_switches.py --cc qcc_zh_v2.exe
python -X utf8 scripts\check_opt_deadzone.py --cc qcc_zh_v2.exe
python -X utf8 scripts\check_imm_store_fold.py --cc qcc_zh_v2.exe
python -X utf8 scripts\check_opt_meta_consume.py --cc qcc_zh_v2.exe
python -X utf8 scripts\check_opt_real_e2e.py --cc qcc_zh_v2.exe
python -X utf8 scripts\check_opt_lsp.py --cc qcc_zh_v2.exe
```
