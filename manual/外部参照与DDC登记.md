# 外部参照与 DDC 登记（G2.3 · 2026-12-20）

> 来源：路线 v2 G2.3「DDC 登记『不做 · 已知缺口』」+ 路线 v3 Gate 3.4「差分 oracle」。
> 目的：把「甲言用什么独立尺子证明自己正确」写死，不让自比（legacy vs IR）冒充他证。

## 一、DDC 登记「不做 · 已知缺口」

| 项 | 现状 | 处置 |
|:--|:--|:--|
| **C 信任根**（`srclib/qcc_x86.c`，旧 frozen 英文实现）| **2026-09-06 封存停更**（tag `jiayan-v1.0-sealed` / commit `54e237ff`）；已无法编译当前规模中文源 | **不做**（历史 oracle 留档，不进 CI/不维护）|
| **第二同代编译器**（独立实现的甲言编译器）| **不存在**；自举 `seed → v1 → v2` 同源共谋，不是独立参照 | **不做**（已登记为已知缺口）|
| 自证 / 他证混淆 | 13 套语料 `SAME` = legacy 后端 vs IR 后端（同作者同读法），**不算他证** | 报数必须写明「对谁」；自证只判确定性，他证判正确性 |

## 二、外部参照（他证线 · 当前）

| 参照 | 判据 | 入口 |
|:--|:--|:--|
| **51 语义锚** | 同一个 `.c`：`gcc -O0` 运行输出 与 `qcc` 输出 **逐字符相同** | `tools/semantic_anchors/run_anchors.py --cc <exe>`（CI zh_chain）|
| **Csmith 薄壳差分 oracle** | N 个随机 C 程序：`gcc -O0` 与 `qcc` 运行 stdout + rc **逐字节相同**；N=500 · 0 差异准入 | `scripts/check_csmith_oracle.py --cc <exe> --n 500 --seed 20261220`（首份 checksum 表见 `_evidence/20261220_g23_oracle/`）|
| **holdout 2–3 套** | 仓库外 `D:\holdout_private`，永不与 13 套公开语料混用 | 选型待大哥裁定（G1.6 manifest；Gate 3.2）|

> 本机（2026-12-20）`where csmith` 无结果 ⟹ 薄壳先用**内置确定性随机 C 生成器**（Csmith 风格：小整数/无符号/数组/结构体/循环/条件/位运算，遵守 `manual/UB豁免清单.md` 无 UB 规则）；
> 若将来安装 `csmith`，保持同一判据与同一 JSON schema 即可切换生成器（字段 `generator` 如实记录来源，不冒充）。

## 三、UB 豁免（先声明，不进比较）

见 `manual/UB豁免清单.md`：`_SETTLED.md` **S-3/S-4（除零）· S-11（求值顺序）· S-13（探针 UB）** 不进差分比较；
`char` 符号性已于 G2.1 定案 `signed`（`@SEM char_signedness = signed`），不再算「实现定义差异」。

## 四、红线

- ❌ 拿 legacy vs IR 的 `SAME` 当权威判据（自证不是他证）。
- ❌ 拿 13 套公开语料当 holdout（已污染，见 `manual/HOLDOUT污染审计.md`）。
- ❌ 差分差异用「豁免」消音：只有 `_SETTLED.md` 登记且属 UB/实现定义域差异的才豁免；真差异必须开单。
- ❌ 差分 oracle 未建（或 N<500）就开 Gate 4.5 / Gate 5。
