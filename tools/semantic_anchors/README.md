# 语义锚（Semantic Anchors）

> **立项**：2026-12-11 · 启元（审计岗）· 大哥令「语义锚这个你本身就可以做」
> **解决的缺口**：假绿台账 **FG-004** —— `scan1.py` 的 SAME 只测「legacy 后端 == IR 后端」，
> **legacy 自己算错、IR 忠实复刻时判据给绿**。

---

## 零 · 一句话

**`SAME` 管「IR 有没有改变行为」；语义锚管「legacy 的行为对不对」。两者正交，缺一不可。**

```
scan1.py  : qcc-legacy.o  ==  qcc-IR.o        （回归判据）
语义锚    : gcc 跑出的输出  ==  qcc 跑出的输出   （正确性判据）← 本目录
```

---

## 一 · 怎么跑

```powershell
cd C:\Users\Administrator\Desktop\qiyuan-jiayan

python tools\semantic_anchors\run_anchors.py                     # 跑全部
python tools\semantic_anchors\run_anchors.py --list              # 只列锚，不跑
python tools\semantic_anchors\run_anchors.py 01_struct_byval_ptr_member   # 只跑一个
python tools\semantic_anchors\run_anchors.py --cc qcc_zh_seed.exe         # 换编译器
python tools\semantic_anchors\run_anchors.py --keep               # 保留产物（排障用）
```

**退出码**：全部 PASS ⟹ `0`；有 FAIL / COMPILE-FAIL ⟹ `1`；锚自身有问题 ⟹ `2`。

---

## 二 · 判据（只有一条，不可放松）

```
gcc -O0 编 → 跑 → 输出 A
qcc      编 → 跑 → 输出 B
判据：A == B（逐字符）
```

**期望值不写死在锚里** —— 每次现场用 gcc 生成基线。所以：
- 锚**永远不会过期**（gcc 行为变了，基线跟着变）
- 不需要相信任何人的结论，跑一遍就知道
- 任何人在任何机器上跑，结果必须一样

---

## 三 · 锚的设计铁律（写锚之前必读）

| # | 铁律 | 为什么 |
|--:|:--|:--|
| 1 | **只用 `%d` 打印 0/1** | qcc 的内建 printf 是手写实现，`%f`/`%llu`/`%p` 的格式能力**不保证与 gcc 一致** ⟹ 用它们会把「printf 格式差异」误判成「代码生成错误」 |
| 2 | **不用地址、时间、随机数** | 输出必须**确定性**，否则每次跑结果不同，判据失效 |
| 3 | **每个锚只打一个形态** | 一个锚失败 ⟹ 一个缺陷族。混在一起就分不清是谁的错 |
| 4 | **≤ 60 行，无外部依赖** | 只要 `#include <stdio.h>`，不引任何第三方头 |
| 5 | **必须有 `main` 且返回 0** | qcc 完整编译要 `main`；返回非 0 会被判 RUN-CRASH |
| 6 | **不用 gcc 特有扩展** | `__attribute__`、`({ })`、`typeof` 之类只在有专门锚时才用，且要注明 |
| 7 | **注释写明「本锚针对什么形态 / 期望暴露什么缺陷」** | 失败时才知道查哪里 |

---

## 四 · 锚清单

| 锚 | 覆盖形态 | 已知状态（2026-12-11 实测）|
|:--|:--|:--|
| `01_struct_byval_ptr_member` | 结构体按值传参 + 指针成员下标（元素宽）| **FAIL** — 越界读 |
| `02_fnptr_neg_longlong` | 函数指针调用 + `long long` 负立即数实参 | **FAIL** — 高 32 位清零 |
| `03_unsigned_cmp_shift` | `unsigned int` 比较 / 右移 | PASS |
| `04_unsigned_extend` | 32→64 位扩展方向（零扩展 vs 符号扩展，含实参路径）| PASS |
| `05_float_ptr_stride` | `float*` 元素步长与读宽 | PASS |
| `06_float_mul_cvt` | `mulsd` 后多余 `cvtsi2sd` 覆盖 | PASS |
| `07_macro_reverse_define` | 对象宏「反向展开」（后文 `#define` 不改写前文）| PASS |
| `08_member_chain_deref` | 成员链解引用层数（`(*p)->f`、三级箭头）| 待测 |
| `09_struct_array_elem` | 结构体数组元素步长（`p[i++]` 按真实 `sizeof`）| 待测 |
| `10_static_arr_width` | 静态数组元素宽（按声明处）| 待测 |
| `11_global_member_write` | 全局结构体成员写（地址 vs 值）| 待测 |
| `12_ternary_ptr` | 三目 + 指针 + 结构体返回 | 待测 |

> 「已知状态」是**立项时**的实测，随时会变 —— **以跑出来的结果为准，不要引用本表**。

---

## 五 · 失败之后怎么办

锚 FAIL ⟹ **先判是谁错**，按审计「现象栏 / 推测栏分离」的规矩：

1. **先看 gcc 输出对不对** —— 如果 gcc 也错，是**锚写错了**（`ANCHOR-BAD`）
2. **qcc 编不过** ⟹ 是 `COMPILE-FAIL`（语言特性缺口，不是错值）
3. **qcc 跑出不同结果** ⟹ 真错值，按下面分流：
   - gcc 输出符合 C 语义 ⟹ **legacy 错，修 legacy**（大哥 11-25「错就得修」政策 ②）
   - 两侧都不符合 ⟹ 先做 gcc `offsetof/sizeof` 对照钉真值（政策 ③）

**不要为了让锚变绿而改锚。** 锚一旦被改绿，它就失去了唯一的价值。

---

## 六 · 与其它判据的关系

| 判据 | 位置 | 管什么 | 关系 |
|:--|:--|:--|:--|
| `H1==H2` | `scripts/build_zh.ps1` | 编译器自举对等 | 管编译器自身 |
| `SAME` | `_t/scan1.py` | legacy 后端 vs IR 后端 | **回归**判据 |
| **语义锚** | **本目录** | **gcc 运行输出 vs qcc 运行输出** | **正确性**判据 |

三者都必要。**语义锚不能替代 SAME，SAME 更不能替代语义锚。**

---

_启元 · 审计岗 · 2026-12-11 · 判据本身必须可复算，否则不是判据_
