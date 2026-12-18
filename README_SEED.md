# 种子二进制（入库说明）

仓库随带**两个种子**：`qcc_zh_seed.exe`（Windows x64 / PE）与 `qcc_zh_seed_elf`（Linux x86-64 / ELF）。
两者由同一份 `srclib_jiayan/qcc_zh.jy` 编译而来。Windows 种子 = 本版不动点 **`8619B8CF`**（SHA256 前 8 位，与 `scripts/build_zh.ps1` 的 `$expected` 一致）；
ELF 种子 = **`CB119943`**（2026-12-19 重出 —— 由同一份主源 `--target=elf` 产出，**= ELF 链自己的不动点**；两条链的目标格式与 ABI 不同，不动点互不相同是正常的）。

## 为什么种子要入库

审计常在干净检出上跑判据；种子不入库时只能拿到旧二进制 → 判据结果与 HEAD 源码不对应
（表现为 union 维度 A9001/HANG、自举哈希对不上）。故 `qcc_zh_seed.exe` 是 `.gitignore` 里 `*.exe` 的**唯一例外**（2026-10-23 强制入库）；
`qcc_zh_seed_elf` 无扩展名，不被 `*.exe` 规则匹配。

## 两个种子

| 文件 | 平台 | 用法 |
|:--|:--|:--|
| `qcc_zh_seed.exe` | Windows x64（PE） | `.\qcc_zh_seed.exe 源.c -o 输出.exe` |
| **`qcc_zh_seed_elf`** | **Linux x86-64（ELF）** | `./qcc_zh_seed_elf 源.c -o 输出` |

`qcc_zh_seed_elf` 是 **POSIX 用户 clone 下来就能跑**的种子（2026-12-17 入库）：默认目标就是 ELF，**不需要先有 Windows**。
两个种子都不依赖 gcc。

## 更新纪律

1. `scripts/build_zh.ps1` 收敛后，把 `qcc_zh_v2.exe` 复制为 `qcc_zh_seed.exe`；
2. **ELF 种子**：`qcc_zh_v2.exe srclib_jiayan\qcc_zh.jy -o qcc_zh_seed_elf --target=elf`；
3. 同步本文件与 `scripts/build_zh.ps1` 的 `$expected`。
