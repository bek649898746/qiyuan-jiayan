# A9xxx 255 呼叫点分类报告（G2.4 · 2026-12-20）

> 口径：`发错误\s*\(\s*"A9\d{3}"` 在主源 `srclib_jiayan/qcc_zh.jy` 的命中数 = **255**
> 台账：`manual/A9xxx分类台账.tsv`（每行一条：line / code / function / category / verdict / message）
> 生成器：`scripts/classify_a9xxx.py --write`（改主源后重跑；判据见同目录）

## 一、按 verdict

| verdict | 数 | 含义 |
|:--|--:|:--|
| 该报 | 252 | 用户源码非法/语义不符，编译器应当拒绝（诊断码正确） |
| 候选bug | 0 | 编译器内部不变量/兜底被用户输入触发 —— 应成单排查 |
| 需裁定 | 3 | 语义/口径待定，需评审 |

## 二、按错误码

| code | 数 | 类 |
|:--|--:|:--|
| A9001 | 146 | semantic/name-binding |
| A9005 | 38 | interface-not-implemented |
| A9006 | 18 | const-qualifier/interface |
| A9007 | 18 | call/named-arg |
| A9002 | 12 | type-mismatch |
| A9004 | 9 | interface/contract-undeclared |
| A9010 | 7 | preprocessor/macro-limit or call-target |
| A9003 | 1 | assignment/borrow-gate |
| A9008 | 1 | other-internal |
| A9009 | 1 | preprocessor/hygiene-limit |
| A9011 | 1 | dataflow-self-cycle |
| A9101 | 1 | other-internal |
| A9102 | 1 | other-internal |
| A9103 | 1 | macro/arity |

## 三、按函数（Top 15）

| function | 数 |
|:--|--:|
| `语句` | 58 |
| `解析` | 55 |
| `块` | 24 |
| `原级` | 23 |
| `后缀链` | 19 |
| `赋值` | 16 |
| `撞词位普查` | 7 |
| `码生成核` | 7 |
| `构初校验` | 3 |
| `词法` | 3 |
| `字段名撞型词查` | 3 |
| `变偏指` | 2 |
| `变参` | 2 |
| `重载校验` | 2 |
| `序平` | 2 |

## 四、候选 bug / 需裁定 清单（3 条）

| line | code | function | verdict | message |
|--:|:--|:--|:--|:--|
| 26715 | A9101 | `原级` | 需裁定 | 过程宏: %s 展开失败 (函数须已定义且返回字符串, 参数须编译期常量, 函数体须 编译期求值 可解释纯函数) |
| 26731 | A9102 | `原级` | 需裁定 | 过程宏: %s 生成代码含非法字符 (词元 化失败) |
| 30649 | A9008 | `语句` | 需裁定 | 有无 |

## 五、处置口径

- `该报`：诊断正确，保持；后续若要收敛错误码体系，按错误码家族迁移为 A1xxx/A6xxx（不在本轮改动）。
- `候选bug` / `需裁定`：逐条读上下文；确为内部兜底被用户输入触发者开单（台账条目），不静默。
