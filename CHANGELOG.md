## 2026-12-30（补）— 对外文档勘误与同步
**数据与说明落后**，本轮一并更正（全部本机实测，2026-12-30）：

| 项 | 原（旧值） | 现（2026-12-30 实测） |
|:--|:--|:--|
| 语料门（legacy vs IR .o 逐字节） | SAME 2052 / DIFF 0 / BOTH-FAIL 223（12-19） | **SAME 2086 / DIFF 20 / BOTH-FAIL 169** |
| 部署体积 | 15.43 MB（10-28 口径）/ 18.08 MB（EN）/ 14.54 MiB（**实为自举产物 v1**，非 seed） | **5.4 MB**（`qcc_zh_seed.exe` 5,632,512 B）|
| 工具链对照 | rustc 1,292 MB | **gcc 773 MB · rustc 817 MB · go 232 MB**（整目录实测）|
| 主源行数 | 54,545（EN）/ 39,374（开关手册） | **63,119** |
| 特性锚 | 1,745 条目 / 1,495 文件 | **1,847 条目 / 1,593 文件** |
| 自举链耗时 | ~830 s（EN） | **127.7 s**（8 核 · 2 段收敛 · 12-30 实测；12-24 旧记 73.5 s） |
| 中文特性锚全量 | PASS 1845 / FAIL 2（12-29） | **PASS 1847 / FAIL 0**（12-30 实测 · `ci_zh_feat.ps1` · 450 s） |
：`README.md` · `README.en.md` · `README_WHY.md` · `llms.txt` · `llms-full.txt` · `manual/语料验收.md` · `manual/工程优势清单.md` · `manual/甲言开关手册.md`（新增 2026-12-30 刷新段：15 个中端位开关 + `QCC_MID_OFF` / `--no-mid-all`；CLI 参数 50 · `QCC_*` 144）。
：`tools/err_anchors/` 219 个错误码锚 + `scripts/check_a1001_shared_symbols.py`。

---

## 2026-12-30 — 中端 15 位全落地 + 中文源码路径 `#include` 打通 + 四工具链五维对照

**这一轮（2026-12-19 → 12-30）**：中端优化位图 15 位全部落地；中文源码路径 `#include` 打通（PE 链）；补齐对外可复跑的判据与基线；与 gcc / rustc / go 做编译速度 · 运行速度 · 编译器体积 · 产物体积 · 内存 五维对照实测。

### 一、中端优化位图（15 / 15 已占 · 每个都能 `--no-mid-<名>` 单独关）

| 位 | 名 | 内容 |
|--:|:--|:--|
| 1 | `dce` | 死赋值消除（SSA） |
| 2 | `cse` | 块内冗余成员 load 局部公共子表达式 |
| 4 | `gvn` | 全局值编号 + 可证片区切片 |
| 8 | `licm` | 循环不变纯计算 + 成员 load 提升 |
| 16 | `rot` | 位旋转识别 |
| 32 | `promo` | 循环标量寄存提升 |
| 64 | `magic` | 常量除 / 余 magic |
| 128 | `unroll` | 已提升循环 ×2 展开 |
| 256 | `inline` | 无循环 static leaf 内联 |
| 512 | `cmov` | if-conversion / cmov |
| 1024 | `argpass` | 多参 Win64 ABI 直传 |
| 2048 | `devirt` | 静态函数指针表去虚化 |
| 4096 | `aa` | 别名 / 逃逸对象精化 |
| 8192 | `loop` | 环侧表只读旁写 |
| 16384 | `ra` | 寄存器分配只读接线 |

`中端掩全 = 32767`（15 位全禁哨兵）· `--no-mid-all` / `QCC_MID_OFF=all` 回 `-O1` 字节。

### 二、中文源码路径 

- **`#include "中文名.h"` 打通**（PE 链）：源文件里直接写中文头名，`qcc_zh_seed.exe -O2` 实测 rc=0、输出 `7`。
- 中文标识符、中文关键字、中英混写在同一条链上（`整 甲 = 1;` 与 `int 甲 = 1;` 并存）。
- **如实写**：ELF 链上 `-I` 指向 9p 挂载（Windows 盘的 WSL 路径）时仍会崩溃 —— 已知待修，不影响 Windows PE 链。

### 三、性能：四工具链五维对照
 5 个程序（C / Rust / Go 四语言等价实现，输出逐字一致），量编译速度、运行速度、编译器体积、产物体积、内存。

| 项 | 甲言 | gcc 14.2.0 | rustc 1.96.0 | go 1.23.0 |
|:--|--:|--:|--:|--:|
| 编译 `hello` ms | 320 | **79** | 171 | 207 |
| 编译期提交内存峰值（进程树）MB | 66 | **25** | 121 | 272 |
| 编译器本体 | **5.4 MB** 单文件 | 40.9 MB（driver+cc1+ld） | 0.04 MB + DLL | 13.1 MB |
| 工具链整目录 | **5.4 MB** | 773 MB | 817 MB | 232 MB |
| `hello` 产物体积 | **29,184 B** | 55,234 B | 4,843,109 B | 2,221,568 B |
| `loopsum` 运行 ms | 68.9 | 59.1 | **32.4** | 108.1 |
| `ptrchain` 运行 ms | 92.8 | 34.9 | **14.0** | 75.0 |

**如实写**：编译速度甲言比 gcc 慢 3.5–4.4×；运行速度 `frames` / `ptrchain` 仍落后 gcc 约 2.0–2.7×；产物体积最小（gcc 的 0.53×）。完整表与量法见 README「⚡ 性能」节。

### 四、判据与基线（对外可复跑）

- `scripts/mid_baseline.py` · `scripts/two_level_gates.json` · `scripts/ir_snapshot_tables.tsv`
- `scripts/check_mid_bit_registry.py`（位号登记自检）· `scripts/check_peak_phases.py`（编译期资源水位）
- `scripts/run_ir_checks.py`（IR 判据总入口）· `scripts/gate_two_level.py`（两级门）

---

## 2026-12-24 — 挂账清底 + 表达式链线性化 + 编译/运行双线提速

**这一轮（2026-12-19 → 12-24）共 180 个提交**：把一批长期挂账的正确性缺陷逐条清掉，同时收了两条性能。

### 一、正确性（挂账清底）

| 簇 | 内容 |
|:--|:--|
| R16–R23 | 指针算术缩放误判、浮点数组名解引用、结构体成员数组字段指针算术、系统声明面补全、typedef 嵌套匿名联合体、多级解引用浮性、**2D+ 数组外层衰减**、全局指针数组深层形态、2D 浮点指针数组 |
| D1576 | **`互斥锁` + `锁住` 双线程丢更新**（修前 2×10000 实测 19988–19999；修后恒 20000/200000）—— `锁住` 曾把解锁登记进末伴，循环体块尾再刷一次 ⟹ 每轮双解锁 |
| D1559 | `~` 应用在无符号表达式上被按有符号递归求值 |
| D1577 | 长表达式链码生成缓存线性化 + **表达式嵌套深度 16384 的 A5001 护栏** |

### 二、性能（详见 README「⚡ 性能」节，全部可复跑）

| 项 | 变化 |
|:--|:--|
| 自举链 | 84.6 s → **73.5 s** |
| `hello.c` 单文件 `-c` | 238.5 ms → **105.1 ms** |
| 码生成阶段 | 40 ms → **3 ms** |
| 表达式链 1000 项 | 37.9 s → **0.15 s** |
| `hello` 产物体积 | 111,104 B → **29,184 B**（gcc -O0 为 55,198 B） |
| `bench/loopsum` 运行 | 420.1 ms → **54.7 ms**（与 gcc -O2 的 52.2–60.4 ms 持平） |

**如实写**：`bench/` 六个程序里 `frames` / `bitops` / `ptrchain` 仍比 gcc -O0 慢 **1.4–2.2×**；
`calls` 优于 gcc -O0。**还没到 gcc 水平**，下一步是寄存器分配与跨块优化。

### 三、判据与锚

- 中文特性锚：**1745 → 1847 条目**（`feat_zh_*.c` **1593 文件**，以 `scripts/gate_baselines.json` 为准）
- 主源：**54,545 → 56,636 行**
- 自举不动点：`8619B8CF` → **`8F0CC7CA`**（`qcc_zh_seed.exe` 指纹同步）
- 新增 `scripts/check_expr_bounds.py`（表达式上下限探针集，13 条）、`bench/` 基准集（6 程序 + gcc 参照）

---

## 2026-11-06 — 双平台自举达成（Linux x86-64 / ELF）

**本项目第一次在 Windows 之外完成自举。**

### 一、路线
**B · 交叉 + 本机自举**（GCC/Clang/Rust 的标准做法）：Windows 侧 `qcc_zh_v2.exe --target=elf`
交叉产出 ELF 版编译器 `qcc_zh_elf`，拿到 Linux 上用它编译自己（stage2 → stage3）。

> 注意：这不是「Linux 上本来就有甲言编译器」。ELF 版是**交叉编译出来的**，靠一组 POSIX shim 让它在 Linux 运行。

### 二、达成判据（可复跑）

```powershell
python scripts/check_elf_selfhost.py       # 需 WSL
```

五项：① 交叉产出真 ELF（魔数校验）② `--help` 可启动 ③ 编 `tiny.c` 输出与 gcc 一致
④ 能编自己（v1）⑤ **`v1 == v2 == v3` 收敛**。

独立复验（审计侧，非执行方自述）：五次独立编译产物 sha256 全等；四个产物
（ELF 版编译器本身 + v1/v2/v3）**逐字节相同**。

### 三、沿途修掉的跨平台缺陷

Windows 上「一直正常」、到 Linux 才暴露的一类问题：

| 症状 | 根因 |
|:--|:--|
| 一启动就 SIGTRAP | 导入槽未实现 → 统一 `int3`；`GetModuleFileNameA` 需映射到 `readlink("/proc/self/exe")` |
| `exit(121)` | msvcrt `strncpy` 未实现 |
| `exit(123)` | `getenv` 未实现 |
| 一申请内存就越界 | 编译器自身 bump 分配器直接写在 `.data` 之后，而 ELF 段 `p_memsz` 只留 1MB |
| 野指针 | vararg 遍历用 **32 位** `sub r13d,8` —— PE 栈在低 4GB 无损，Linux 栈在 `0x7fff…` 被截断 |
| `R822` 全局表地址越出 32 位 | 全局表指针是 32 位整，Linux `mmap` 返回高地址 |
| **产物不确定（差 4096 字节）** | `fwrite`/`fputs` 内联用 **32 位**原语把指针存进帧槽 —— PE 栈低地址无损，Linux 截断 |

**共同点：Windows 的地址空间布局把这些缺陷全掩盖了。** 它们在 PE 上一声不响地"正常工作"。

### 四、不动点：两个平台各一个，互不相同

- **Windows / PE 链**：以 `scripts/build_zh.ps1` 的 `$expected` 为准
- **Linux / ELF 链**：`v1 == v2 == v3`，以 `scripts/check_elf_selfhost.py` 输出为准

**两者不同是正常的** —— 目标格式与 ABI 不同，二进制必然不同。（本文件不写死具体哈希：主线每推进一步就会变。）

### 五、新增的判据与语料

- `scripts/check_elf_selfhost.py` —— ELF 侧自举五项判据（含 gcc 对照）
- `scripts/check_elf_lua_run.py` —— Lua 5.4.7 全部 33 个 `.c` 在 ELF 上编译 → gcc 链接 → 运行 → 与 gcc 逐字节对照
- `tests/corpus/lua-5.4.7/` —— 第三方测试语料（MIT，归属与来源见该目录 `README.md` 与 `NOTICE` 第五节）

---
## aad800a9 (2026-10-20) — 对外线整改 + 外部审计响应

**为什么补记**：CHANGELOG 此前停在 2026-08-27（近 2 个月未更新），
期间施工线持续迭代、对外线完成三轮外部审计整改。本条目补记 10-20 当日的对外线工作。

**一、可验证性建设**
- 新增 `scripts/verify_90s.ps1`：零依赖自证 8 项，实测 **9.2 s**（此前唯一自证路径是完整自举 20.8 分钟）
- 新增 `scripts/verify_multilang.ps1`：九线入口验证，实测 **31.6 s / 9-9 通过**
- 新增 `examples/multilang/`：九条语言线源码归档（**85 文件 / 50,692 行**）
- 全量压测 85 文件：正例 **70/80 = 87.5%**，负例 3/3 如期报错，10 个失败根因全部定位

**二、文档口径统一**
- README 顶部加「版本提示」：挡旧口径（五代全等 / 650993A2 / 33,743 行）误读
- README 新增「已知问题与口径说明」：回应外部审计 8 条（认 3 条真问题）
- 新增 `manual/编译期检查清单.md`：比 C 多拦的 6 类编译期检查
- 新增 `manual/工程优势清单.md`：5 条可量化工程优势
- 新增 `manual/源码导航.md`：35,264 行怎么读（5 个巨型函数占 46%）
- 新增 `README.en.md`：英文入口

**三、英文链撤出对外路径**
- `build.ps1`（英文链）从文档、脚本表、CI 三处撤出
- 原因：非仓库根目录会静默产出缺运行库的残缺编译器（rc=0 但运行即 0xC0000005）
- CI 的 `bootstrap` job（验英文链 + expected=650993A2 旧值 + 五代全等旧判据，**必然失败**）替换为 `zh_chain` job

**四、本次审计确认的三处文档矛盾（已修）**
- `AGENTS.md` 与 `manual/快速上手.md` 写「42 个关键字」→ 实为 **38 个**（15 语句 + 23 类型修饰）
- README 第 8 条 CI 描述滞后（仍写「两个 job、第二个跑英文链」）→ 实为四个 job，第二个已是 `zh_chain`
- CHANGELOG 停更近 2 个月 → 即本条

**未修（如实登记）**
- 英文链静默降级根因（找不到 `qcc_rt.c` 时不报错）—— 需改编译器源码
- 完整自举判据（`v1==v2==39C6FC81`，≈830 s（8 核））未进 CI —— 全链唯一没被机器守护的验收点

---
## 9F268F7 (2026-08-27)

**硬上限拆除 v1.2 步骤0-6（optimizer 前置地基）— 12 语料全量回归绿**

- **步骤 0/3/4/5**：FFmpeg demux 收尾（ce64822）+ P0 struct 表 256→4096 + 字段 256→1024 + STYPES_CAP 同步（9c2c53e，自举 CBB084D9）+ P1 六表扩容 + v1.2 配套数组同步（fb0a071，自举 1181D73E）
- **步骤 6 诊断清理（9f268f7，自举 3F6F72E0）**：删除语料攻坚 QCC_DBG_* 诊断 66 处（QCC_STAGE/DUMP_SRC 9 + 非 NS 57），保留 QCC_DBG_NS 19 处常驻命名空间调试；头部拔桩注释同步；修复删桩后 _tk0 未用变量残留
- **三语料收官**：OpenSSL crypto 64/65（provider_predefined 深水区遗留）+ PostgreSQL common/port 104/106（SSE 汇编跳过）+ TCC 根目录 23/24（il-gen.c 平台弃用）—— 施工日志已归档至 memory/construction/
- **验证**：自举五代全等（新不动点）+ 325/325 + 20/20 + full_regression 7 语料 + diff_gate 400 轮 + cpython 127/127 + modules 57/59 + ffmpeg libavformat/avcodec + 12 语料全量回归 PASS

## 650993A2 (2026-08-24)

**Phase3: IR 重构上主线 — IR 骨架进编译器 + 部分 case 迁移（重构版本本地提交，不推远端）**

- **IR 骨架**（ir_emit/ir_flush + 18 种指令）进入 srclib/qcc_x86.c（seed/ + srclib_jiayan/ 镜像同步）
- **迁移 case**：控制流（if/while/ternary/break/continue/goto/label）+ 32位/LL64/double 运算 + 局部变量读写 + static 读
- **直译 SHA 全等**：新旧编译器编译同一份源码产物一致（qcc_work.jy + 5 个 git 文件 diff/sequencer/reflog-walk/revision/dir）
- **不动点演进**：编译器源码加 IR 骨架 → 编译器二进制变 → 自举不动点 b44e2df8 → **650993a2**（直译全等 ≠ 编译器二进制全等：IR 化保 codegen 产物全等，编译器自身含 IR 代码）
- **验证**：自举五代全等 650993a2 + H1==H2 + 325/325 + 20/20 + git 612/612 + 冒烟全通
- **下一步**：case 4（函数调用，最重）/ case 15（成员访问）/ case 10（struct/指针赋值）→ 阶段 C: pass 框架 + 定律接口位预埋

## 2026-08-24: /dev/null→nul 映射修复（git 交付物 P0，GIT_RUN_ADAPTATIONS 第 17 处）

- **外部验证者反推指控 + 启元实测确认**：交付的 `git_jiayan_v1*.exe` 连 `git version` 都跑不起（`fatal: could not open '/dev/null'`，exit 128）——封存 1.0 交付物级缺陷
- **根因链**：①Windows 无 /dev/null 设备 ②`compat_mingw.o` 被链接脚本 `_git_link_t49d.py` 排除 → mingw_open 的 /dev/null→nul 映射不生效 ③甲言替换版 `open()`（compat/prelude_mmap.c）未补映射 → `sanitize_stdfds` 的 `xopen("/dev/null",O_RDWR)` 无条件失败（KNOWN_ISSUES P0-1 "--version 崩溃"即此根因）
- **修复**：`open()` 加 6 行 /dev/null→nul 映射 → 甲言编译器重编 `compat_prelude_mmap.o` → jyld 重链 455 对象 → `git_jiayan_v1_fixed.exe`
- **验证（决定性实验）**：`git version 2.45.2` ✅ + init/add/commit/log/status/diff/rev-parse 全链路 ✅ + 回归 **24/24** ✅（与系统 git 逐字节一致）
- **交付**：`git_jiayan_v1.exe` 正式替换为修复版（坏版备份 `.broken_devnull`）
- **教训（焊死）**：改 git 适配层后必须重跑运行冒烟（git version 起步）——"编过了"≠"能跑"；编译器自举不动点 650993A2 不受影响，Phase 3 IR 重构不阻塞

## B44E2DF8 (2026-08-24)

**Phase2: 汇编器提速优化1 — 非-S模式跳过final gen_code (飞轮第一齿轮)**

- **插桩定位**: gen_code 3遍(0.78s/遍)占编译66%, var_lookup 34万次但每次1 strcmp命中(非O(n²)), v1慢4倍=qcc codegen低效机器码(Phase 5范畴)
- **修复**: 非-S模式跳过 final gen_code (gen_final仅影响-S文本, 不影响机器码); -S保留final, -c本就单遍(H1==H2不受影响)
- **收益**: gcc宿主 3.8s→3.16s(-17%), 自举v1编译 14.6s→10.7s(-27%), 验证循环飞轮提速
- **验证**: 自举五代全等b44e2df8 + H1==H2 + 325/325 + 20/20 + git 612/612 + 冒烟全通
- **验证策略分层(项目口径)**: 纯性能优化走轻量闭环(自举+H1==H2+325+Git冒烟), Git全量编译降频为语义改动/封存节点/定期

## 3B4002D2 (2026-08-24)

**t35v: reflog 崩溃根治 + 封存收尾 (拔桩 + seed 刷新) — 功能全链路打通**

- **reflog 崩溃根治（四大 qcc bug 链式）**: ①sizeof 双层解引用只解析一层(→CALLOC_ARRAY 只分 8B → reflog_walk_info 越界 SEGV) ②逗号续行 struct 字段大小不继承(→布局 36+4 错 → parse_object 全 NULL) ③fseek 分派 no-op(→反向读 reflog 空 → rev-parse 'log is empty') ④fread 返回字节数非元素数(→files-backend nread!=1 → 'cannot read 403 bytes')
- **拔桩**: getenv(n)=0 宏禁用全部 QCC_DBG/QCC_STAGE/QCC_DUMP 调试输出（72 处，保留源码结构）
- **seed 刷新**: 同步 seed/ 快照（qcc_x86.c/qcc.jy/qcc_rt.c/asm_zh.c/jyld.c 至拔桩版）
- **read_file 上限 1MB→2MB**（qcc_x86.c 自身 1.05MB 超限）
- **验证**: 自举 v1==v5=3B4002D2 1-cycle + 325/325 + behavior 20/20 + git 回归 24/24 + reflog/rev-parse HEAD@{N}/log -g 对照原生一致
- **封存状态**: 功能全链路 ✅（init/add/commit×2/log/status/diff/branch/show-ref/ls-files/cat-file/reflog 全通）+ 拔桩 ✅ + seed ✅

## 09F04D7C (2026-08-23)
**t35k: cat-file 短 SHA 三连根因根治**

- t35k (09F04D7C): struct 字段数组维度改 const_expr_eval（hex_pfx[GIT_MAX_HEXSZ+1] fsz 0→65）+ typedef 1B 指针参数 esz（uint8_t* kpfx[i] ×4 修复）+ uintptr_t 减法不缩放（cb_node_of p-4 修复）→ cat-file/rev-parse 短 SHA 与 system git 全一致，log --format=%cI/%aD 等 7 个格式 SIGSEGV 恢复

## 6D8721FF (2026-08-23)

**t35 系列: 格式化输出家族全清 (t35e→t35j)**

- t35e (5B82A0D9): va_list/vsnprintf 全链修复 + %*s/%*I64u 宽度 + %0Nd 零填充
- t35f: git diff 完整输出修复 (quote_c_style, git 源码 7 文件)
- t35g (3498A9B0): %+d/%+05d 恒正号 (git Date +0800)
- t35h (C9B6E26A): %s 宽度填充 (%Ns/%*s)
- t35j (6D8721FF): const char*arr[] 指向元素大小 (p_inner)
- 每版均: 五代全等含 v1 + H1==H2 双链合一 + 回归 325/325 + behavior 20/20

## 15089135 (2026-08-23)

**t49g: 审计 郑启灵 刻入甲言本体 + git 全链路打通 (H1==H2 双链合一, 五代全等)**

- **审计 郑启灵 刻入本体**: selftest 三重身份「铸基 郑宇和 · 自举 郑启元 · 审计 郑启灵 · 种子 828」, lexer 关键字 启灵 (与 宇和/启元 同 NK=828) — 审计从外部动作变语言本体身份
- 此前代际: t49f (D443F953) sizeof(void**)=64 根治 / t49e (ADF8FB00) status --short 空输出根治 4 修 / t49d (1532A847) strtoul 恒返 0 根治 / t49c4sync (0ACA68FA) H1==H2 镜像双链合一 7 处同步 / t49 (370DB51D) 6 bug 根治 (inflate x2 + qcc x4) / t47 (bd3e48e3) %o/%I64u/struct 拷贝 / t46 (e8aee877) branch 五连修 / t45 (B43909BF) init/commit/diff 全链路
- **H1==H2 严格达成**: C源链 == 镜像链 == 15089135 (gcc宿主编C源第一代全等不动点)
- 自举: v1..v5 = 15089135 五代全等, 测试 325+20 全绿, expected 同步

## 3AF2F1EF (2026-08-22)

**commit 全链路最后一层: 双指针字段双层下标修复 (#44) + 修改型 commit 打通**

- **#44 双指针字段双层下标**: struct T ** 双指针字段 (slab[i][j]) 作数组基时第二维元素大小被丢弃 → &slab[0][1] 落 slab[0].size 字段 → 修改型 commit 摘要崩。stypes 新增 ffins(最终元素大小)+fdeep(指针层级), 6 处注册点同步, case-15/14 修正
- 修改型 commit (second) exit=0 + git add exit=0
- 自举: v1..v5 = 3AF2F1EF 五代全等, 测试 325+20 全绿, git 回归 24/24

## 97fc69b (2026-08-22)

**qcc 7连修打通 git commit 全链路 (#39-#43 + inflate) — root commit 摘要 diffstat exit=0**

- **#42 compat_prelude.h 完整 RFC-1951 inflate**: fixed/dynamic Huffman + LZ77 长度距离匹配 — 读真 git 的 Huffman 压缩对象 (互操作档达成!)
- #39 var_big_param 误判指针参数 / #40 bigsz 误判指针数组 / #41 mem_addr 成员链基 (新增 mem_ty) / #42d node_psz 数组字段指针算术 / #42e typedef struct 参数 / #43 typedef struct 逗号续行 fsz 继承
- root commit 摘要 diffstat 成功 exit=0

## E5897105 (2026-08-22)

**sha1 长对象哈希全链路修复 (#35/#36/#37) — hash-object 全长度与 python 一致**

- #35 全局数组推断越界 (timezone_names 44 判 132) / #36 匿名 struct ull 字段 (blk_SHA_CTX.size 4B) / #37 const char* cast pesz (data+left 按 4 缩放)
- hash-object 全长度 (1..1000B) 与 python 一致; git 24/24 回归全绿

## A712B56B (2026-08-22)

**#34b is_arrow 成员结构赋值三层根因 (revision.c rev->date_mode.type=)**

- nested 分支只存首4字节 / 参数指针32位加载截断 / struct值参数RHS槽需读地址
- git 24/24 回归全绿

## 2C328901 (2026-08-22, 在途未封存)

**git 攻坚最后一公里: struct tm 修复 + 编译器本体 5 bug 根治 (决策: 修编译器而非改 git 源码)**

- **struct tm 未定义 (#29)**: compat_prelude.h 补 MinGW 布局 struct tm (9 int = 36 字节, tm_year@20, tm_wday@24) + lexer 吞 __extension__ — git log 日期全崩根因 (%ad/%cI/%aI/%aD/medium/fuller 的 Date 行)
- **qcc bug #27**: 64位返回值被 movslq %eax 截断 (140728898420658 变 -78) — 加 fn_ll_sig 结构记录函数返回 long long
- **qcc bug #21**: 全局 struct 双指针步长 = sizeof(struct) (display_notes_trees[i] 步长 56 应为 8)
- **qcc bug #25**: sret 嵌套调用崩 (show(make_dm(t)) 作为参数) — case-4 参数 sret 分支
- **qcc bug #28**: 一元负不传播 nll (INT64_MIN 编译错 → date_overflows 误判)
- **qcc bug #25b**: &大结构值参数 (show_ident_date &mode 错)
- **验收转向**: 回滚 git 源码 workaround (notes/pretty/date/log-tree), 原版 git 零改动全链路验收
- 自举: v1..v5 = 2C328901 五代全等 (启元独立实测), H1==H2 保持
- 状态: QCC_FORCE 全量重编 git 635 文件进行中

## F97BBFA7 (2026-08-21)

**宏展开层根治 + 常量折叠 + 全局初始化器 (git 头文件层问题)**

- 宏展开层: #undef 删除对象宏 (obj_del) + 条件编译栈 (假分支 #define/#undef 不误执行) + 深度≤32 防自引用 (无限递归根治)
- 全局 const 常量折叠: GIT_SHA1_HEXSZ=(2*RAW) 编译期折叠成 40 (原跳过 → .data 槽 0 → 跨 .o 读垃圾)
- &target 8字节指针槽 ADDR64 重定位 + 字符串字面量初始化器 (const char *g = "str")
- 自举: v1..v5 = F97BBFA7 五代全等, H1==H2 保持

## 8B153F9C (2026-08-21)

**config_set 布局根治 + master.lock 修复 + add 打通 (qcc bug #7/#8)**

- Bug7: st_field_pel 对前向声明 struct 指针字段返回 4 → config_set 只分 4 字节 → hashmap 越界 (add SEGV 根因, sizeof(*(repo->config))=4), 修复 fpels<=0 时 fallback 字段类型大小 (4→72)
- Bug8: open() 的 flags|O_BINARY 被 [OPEN] 调试 fprintf 变参槽覆盖 → master.lock 打开失败, 移除 prelude_mmap.c 两个 [OPEN] 插桩
- 111 处 git 源码插桩剥离 + ref-cache.c QCC_DBG_REF 残留修复
- 成果: add 真写通 (index 104B + blob 33B) + status/write-tree 打通 (tree oid, zlib 解压验证有效)
- 自举: v1..v5 = 8B153F9C 五代全等, H1==H2 保持

## 6A0C6A16 (2026-08-21)

**var_last_idx 静态变量索引修复 (commit 内存污染方向)**

- var_static 匹配旧条目时 vcnt 不变 → 调用者 vars[vcnt-1] 误写中间变量 (current_ref_iter 全局声明把 prefix_ref_iterator_begin 的 _sz st_idx 写成 57)
- 自举: v1..v5 = 6A0C6A16 五代全等, H1==H2 保持

## 182D9D2C (2026-08-21)

**前向声明 struct 指针字段 fpels 回填 (config_set 根治深化)**

- st_field_pel 对前向声明 struct T *field 的 fpels 也要回填 — 原只回填类型索引, fpels=0 → st_field_pel 默认 4
- 自举: v1..v5 = 182D9D2C 五代全等, H1==H2 保持

## F5DDC673 (2026-08-20)

**H1==H2 恢复 — typedef ll 镜像补全 (破链修复)**

- 7c6af5f 8连修的 typedef ll 只改 C 源漏镜像甲言源 → 破链 (H1!=H2 跑 4 小时)
- qcc_work.jy 补 typedef ll 镜像 (is_ll/is_uns 判定) → 双份一致 → H1==H2 恢复
- 自举: v1..v5 = F5DDC673 五代全等 (C 宿主重推第一代全等 = 路B目标态)

## 4272AFD2 (2026-08-18)

**乙层补丁落地 + 链式 AST 扩展 + 指针数组修复 (外部 AI 审计 7 hunks + 自举暴露 3 深坑)**

- **乙层硬上限 ×3** (外部 AI 审计): st_add/Nd 满则 [ERR]+exit(1) 不再返回 -1 (防 stypes[-1]/nv[-1] 越界写); Nc 子节点超 256 不再静默丢弃 → [ERR]+exit(1) (原静默丢弃 → 编译产物缺语句)
- **CI 退出修复 ×4** (Server 2025 CI 全崩根因): emit_crt_stub — `_start` 开头 `mov rbx,rsp` 保存 loader 栈, 各段改 `mov rsp,stk_top` 重建自备栈, ExitProcess 前 `mov rsp,rbx` 切回 — ntdll LdrShutdownProcess 的 _chkstk 按 TEB 栈探测, 自备栈 rsp 不在 TEB 内 → 0xC0000005
- **根节点 Nc 豁免**: 自举暴露 — 编译器自身 283 函数 > 256 根子槽 (函数由 fdef_list 保留, root_global 从未被读, 溢出无害); 加 nc_root_p 豁免
- **链式 AST 扩展**: git 大函数体 > 512 语句 (sequencer.c 等) — n0..n255 + nx[256] 扩展槽 (512) + nchain 溢出链 (无界); 原静默截断大函数尾部 → git 函数错乱
- **静态指针数组 2D 修复**: `int *nx[8]` 全局指针数组 — (1) cg_mem_ptr 去掉 p_esz==0 限制; (2) 静态分支补 cg_mem_ptr 设置; (3) cg_mem_frow 指针数组按指向元素缩放 (局部+静态, 类型标志推导 pointee); (4) p_esz 保持数组元素大小 (is_struct_elem 判定不破坏) — 原第二维按 8 缩放 + 不解引用指针槽 → 越界 (自举 CG-BAD)
- 验证: v1..v5 = 4272afd2, 回归 261/261, 473/473 git .o 重编零失败, 链接 32.6MB
- 冒烟: git init 仍卡 config 读取 (fgetc(f) 读文件返回 0 — if 块内调用错位, 独立下一步)

## B9C1B056 (2026-08-18)

**git init 攻坚 — 5 个 qcc 误编译 (多级箭头取址/char**/逗号 struct/字段类型继承/sret 误判)**

- **#24 收官: 多级箭头链取址多解引用**: `&o->m->in->buf` — case-15 nested 分支 fsz==8 无条件 `mov rax,[rax]` 忽略 cg_no_deref/cg_addr_of → check(&...->path) 收到"值"当指针崩。修: nested 分支 1/2/4/8 字节加载全部以 !cg_no_deref && !cg_addr_of 守卫 (顶部分支 8715 早已统一守卫)
- **char**/T** 局部变量元素宽**: `char **addr` 局部只数一个 * → p_esz=1 → *addr 字节加载/addr[i] 步长 1 → 解引用垃圾地址崩。修: 数指针层级 (ptr_depth), 深度≥2 设 arr_esz=8 (主声明+两处逗号路径)
- **逗号续行 struct 字段缺类型索引 (list_add_tail 崩)**: `struct list_head { struct list_head *next, *prev; }` 的续行 *prev 只继承大小未继承类型 → st_field_ty_idx=-1 → mem_addr 链失败 → 嵌套存储丢弃+无配对 push → ret 弹旧 rbp → SEGV。修: sty_persist — ST 分支设类型索引, 逗号续行继承, ; 重置 (全局+局部两条 struct 解析路径)
- **sret 返回类型误判 (git_config_from_parameters return 写成写 [fn])**: fn_ret_si_map 按 func_tbl 索引, pass 2 重排后取到别的函数返回类型 → int 返回函数被误判 sret → case-6 return 拷贝到 arg1 指向缓冲 (fn 函数指针!) 崩。修: fn_ret_name_get 名表优先 (fn_ret_name_has 区分「记录为 -1」与「无此函数」), 索引表仅回退
- **结构体逗号声明花括号初始化器被吞**: `struct strbuf dir = STRBUF_INIT, gitdir = STRBUF_INIT, report = STRBUF_INIT;` — 逗号路径用 Nc(d2,expr()) 解析 { → 失败 → 初始化器丢+后续逗号变量未注册 → buf=NULL / 调用参数链用上次返回值 → git init/config 崩。修: 逗号 struct 变量走 brace_fields (局部+全局两条路径)
- 验证: v1..v5 = b9c1b056, 回归 261/261, 473/473 git .o 重编零失败
- 冒烟进展: git init 不再 SEGV — 创建 .git, 深入 config 机制 (当前卡点: fgetc(f) 读文件返回 0 — if 块内调用被错位重编译, 下一步)

## C2FB1D54 (2026-08-17)

**Git --help 攻坚 — 9 个 qcc 误编译 (char++/指针字段/ginit/指针数组)**

- --version 修复后, --help 路径逐一暴露 9 个真实编译器 bug (详见 memory/construction/20260817_help_9bugs.md)
- 关键: char 数组 ++ 32 位 RMW; ptr->字段[i] 不解引用; #define 八进制; struct 指针全局初始化; coff ginit 放置; 指针数组 brace init/拷贝/箭头
- 修法: qcc_x86.c 9 处 + compat_prelude.h offset_1st_component 盘符
- 验证: v1..v5 = C2FB1D54, 回归 237/237, --version exit=0
- 挂起: config.o struct 数组元素立即数源 bug (--help 当前卡点)
- 进展: 最小复现 regress_const_structarr.c (const struct P arr[] = {{"a",1},...}) 崩 0x404890 — 崩溃在 main 的 7 参 printf 参数求值 (成员访问+sizeof), 不在 ginit; gdb 显示 [0x30] 基址混乱。修复后回归 → 重建 git → 冒烟 (git init→add→commit→log→branch→checkout) 继续抓 bug

## 025b759D (2026-08-17) — git 冒烟攻坚 5 bug

**git init→add→commit→log→branch→checkout 冒烟测试抓出 5 个新 qcc 误编译 (10-14)**

- **#10 sizeof(varname[0]) 单括号漏处理**: `sizeof(arr[0])` 被解析成 `sizeof(arr)[0]` → 常量 48 当基址解引用崩。修: sizeof(varname) 分支跟踪 esz + 消费 [0]
- **#11 匿名内联 struct 数组双重消费 `{`**: `struct X {...} arr[] = {{...}}` 的 brace_arr_init 前 tk++ 已消费外层 `{` → 元素花括号丢失 → 整元素赋值/字符串字节拷入。修: anon_unsized 分支不预消费; 附带修元素数扫描 (d0==0→d0==1, 起点落外层 `{`) + 尾逗号不计
- **#12 ginit 代码gen 非静态跨函数同名变量遮蔽**: path.o 的 `static char *suffix[]` 被其他函数同名本地 `char *suffix` 遮蔽 (ginit 子程序发射点 fvb[gfn]/cg_blk_end 未正确设置) → 数组元素赋值错编成指针解引用。修: var_codegen_visible 在 cg_ginit_ctx 下非静态返回 0
- **#13 指针字段作数组基不设 cg_mem_frow**: `ctx->out[ctx->cpidx++] = argv[0]` (char **out 字段) 编译成字节存储 → 指针截断 → git init 目录参数丢失 "cannot mkdir :"。修: base_is_ptrfield 分支补设 cg_mem_frow=st_field_pel
- **#14 size_t 被当 int 4 字节**: qcc_rt.c 内建 prelude `typedef unsigned int size_t` + struct 字段解析器忽略 typedef 大小 → struct strbuf {size_t alloc,len; char *buf} 布局错 buf@8 → strbuf 全错位 → git 崩。修: qcc_rt.c size_t→unsigned long long; compat_prelude.h 加 typedef; tdefs 加 sz 字段记录 typedef 基类型大小, 字段解析器按 sz 注册
- 验证: v1..v5 = 025b759d, 回归 249/249, 473/473 git .o 重编零失败
- 冒烟进展: 全崩 → init 深入 setup (当前卡: strbuf_realpath NULL path, commit 仍崩 — 下一轮)

## cdb685ba (2026-08-17) — coff extern 全局成员全链路 6 bug (15-16)

**init 卡 strbuf_realpath NULL path → 深挖出 coff 模式 extern 全局 (off<0) 被各 codegen 路径 if(off>=0)/if(o>=0) 门控排除的系统性问题**

- **#15** case 10 普通赋值 extern 全局 (git_work_tree_cfg = xgetcwd()) 只发 call 不存储 → init_db 兜底失效 → set_git_work_tree(NULL)
- **#16a** case 15 箭头成员读取 extern 全局指针 (the_repository->worktree) 的 o>=0 门控 → 空函数返回垃圾 (get_git_work_tree)
- **#16b** case 15 指针字段解引用条件 `st_field_el==8` → `st_field_row==8` (fpel 修复后 char* el=1 漏判 → 返回字段地址)
- **#16c** case 10 箭头成员赋值/var.field 的 extern 指针 base 加载 (else ptr=0 / off>=0 门控) → the_repository->worktree=val 写 [0]
- **#16d** write_coff_obj 全局指针 `= &var` 走 ginit 运行时赋值, coff 多 .o 时 ginit 子程序不被 main 所在 .o 调用 → 指针保持 0。修: .data 静态 ADDR64 重定位
- 验证: v1..v5 = cdb685ba, 回归 254/254, 473/473 .o 零失败
- 冒烟: init 推进到 hold_lock_file_for_update_timeout lk=NULL (写 config 阶段) — 下一轮

## 52B01059 (2026-08-17)

**Git 编译攻坚第 N 轮 — git --version 退出崩溃 0xC0000005 根因修复 (struct stat 未注册) + 八进制字面量**

- 根因链: qcc 跳过系统头 `<sys/stat.h>` → `struct stat` 未注册(si=-1) → blk() 局部 `struct stat st;` 因 `si>=0` 门控完全**不登记变量** → `&st`/`st.st_mode` 解析失效不发码 → `git_fstat(fileno(stdout), &st)` 编译成 `git_fstat(fd, fd)` (arg1 复用 arg0 的 rax) → msvcrt `_fstat(-1,-1)` 内部崩 (git_jiayan_v1.exe --version exit=0xC0000005)。abspath.c is_directory 等 40+ 含 struct stat 的文件同样中招。
- 修法: compat_prelude.h 预置 MSVCRT 布局 struct stat (48B, st_mode@6) + struct utimbuf (16B), 系统头跳过后类型可解析 → 变量正常登记。
- 附修: #define 值解析无八进制分支 (pp_def_parse + lexer 数值收集两处) → `S_IFMT 0170000` 存成十进制 170000 (0x29810) → git S_IS* 模式检查全错 (is_directory 恒 false)。
- 验证: v1..v5 = 52B01059 (五代全等), 回归 233/233, 473/473 git .o 重编零失败, git_jiayan_v1.exe --version exit=0

## DB4BEBC3 (2026-08-13)

**Git 编译攻坚第 6 波: 全局 long long/double/unsigned 算术 64 位修复 + 测试入口修复**

- 根因: var_is_ll/var_is_dbl/var_is_uns 三个 parse 期查找只扫 `i >= parse_base`(函数内 = fvb[fvn]), 把全局变量(在 parse_base 之下)漏掉 → 全局 long long 变量在 parse 期没标 nll → 乘法/复合赋值走 32 位路径 (b_global `6000000000` 打印成低 32 位 `1705032704`)
- 修法: 三个 var_is_* 各加一段全局回退扫描 `[parse_base-1, 0]`, 只取 `is_static && !var_static_kw`(排除函数内 static); 宿主 + 镜像同步
- 附带修复: b_hex.expected 更新为已实现的 %08x/%#x 行为; build.ps1 [4/4] 朴素测试循环改为 run_tests.py(处理 @EXPECTED compile_fail); run_behavior.py 跳过无 .expected 的测试; _git_trycompile.py hash.c→hash-lookup.c
- 验证: v1..v5 = DB4BEBC3 (1-cycle), 测试 220/220, H1==H2 196/196, v4 Git 核心 17/17

## 0A3E16B5 (2026-08-13)

**Git 编译攻坚第 5 波: bump 堆预算 44MB→64MB — revision.c v4 崩溃根因修复**

- 根因: revision.c (Git) 编译时 bump 堆实测 55.2MB > data_extent 堆预算 44MB (0x2C00000) → malloc 越界 ~2MB 写穿栈帧 → obj_macro_expand 局部 s 被源码文本覆盖 → s[i] 读非法地址 0xC0000005 (之前误判为 isalnum 包装函数 codegen bug, gdb watch 红鲱鱼)
- 修法: data_extent 堆预算 0x2C00000→0x4000000 (44MB→64MB), stk_top 抬高 20MB; 宿主 + 镜像同步
- 结果: v4 编译 Git 核心 17/17 (revision/commit/object/cache-tree/pretty/date 全部通过, 原 12/16)
- 验证: v1..v5 = 0A3E16B5 (1-cycle), 测试 220/220

## 53744A1D (2026-08-13)

**revision.c 崩溃深挖: v4 obj_macro_expand 大输入栈破坏 (qcc codegen 深层 bug 定位)**

- exp_args 参数预展开加 ai<16 边界 (防御性, an 超限防越界写栈)
- revision.c v4 崩溃链完整定位: 22前置+decorate+string-list+refs → v4 fn_macro_expand_to 展开 git-compat-util.h 的 BUG_fl/__attribute__ 宏 → parse 栈被破坏 → obj_macro_expand 入参 exp_src 被破坏 (0x40854b, strlen(s)*2 特征确认) → 崩溃
- 根因: qcc (v4) 的 codegen 对 obj_macro_expand 处理 790KB 大输入时局部变量被破坏 (i/s 变垃圾); C 版 gcc 编译正常 → 需深入 qcc codegen
- 验证: v1..v5 = 53744A1D (1-cycle), 测试 220/220

## 26CAD768 (2026-08-13)

**Git 编译攻坚第 3 波: fn_macro 预处理行跳过 + C 宏参数预展开 (revision.c 链路定位)**

- fn_macro_expand_to 跳过预处理行: #define 行内宏名被当调用展开 → commit-slab 大宏递归 (obj_macro_expand 同款)
- C 宏替换参数预展开 (蓝色油漆不含实参): ADD(MUL(2,3),TWICE(4)) 的 TWICE→ADD 应展开 — regress_fn_macro_nest 回归修复
- revision.c v4 崩溃精确定位: string-list.h 拼入 + refs.h + decorate.h 组合 → v4 pp_include_expand 字符串越界读 (0xC0000005; qcc 的 exp_src v4 可处理 → 确证 pp 阶段); 下一轮攻坚目标
- 验证: v1..v5 = 26CAD768 (1-cycle), 测试 220/220, Git 核心 qcc 15/16 + v4 12/16

## FA38C42B (2026-08-13)

**Git 编译攻坚第 2 波: 宏体系 4 修复 + 声明体系 3 修复 + pp_guard 扩容 (revision.c 链路)**

- 宏互递归防展开栈: fn_macro_expand_to 加 fn_exp_stack — self_fmi 只防直接自递归, A→B→A 无限递归栈溢出 (Git hashmap_for_each_entry 链; 最小复现 AA→BB→CC→AA)
- C 宏替换参数预展开: 普通实参完全展开 (蓝色油漆不含实参), #/## 参数用原样 — ADD(MUL(2,3),TWICE(4)) 的 TWICE→ADD 应展开 (regress_fn_macro_nest 回归修复)
- pp_guard 128→2048: dir.c 头文件链满 → CONFIG_H 注册被丢 → 重复 include 重复展开 → 同名 fn_macro 重复收集 → 互递归 (dir.c 0xC000003D)
- 声明多 VK 循环消费: static const int arr 的 int 残留 → 变量未注册 → 运行崩溃 (revision.c lookup_other_head)
- * 后 const 消费: const char *const arr[] 声明被跳过 (同步镜像)
- static 数组 brace 初始化: 原走 expr() 无法解析 {…} → 崩溃; 改 brace_arr_init 挂 ginit (main 入口一次)
- brace_arr_init 加 esz 参数: char *arr[]={} STR 存地址 (原 copy bytes → 元素=字符 → 解引用崩溃); 同步 C 版 (原镜像缺 → static const char*[] 崩)
- 镜像 struct 字段 DK 循环 ×6: const char *name 的 * 不消费 → 字段死循环 (hash-ll.h git_hash_algo)
- 验证: v1..v5 = FA38C42B (1-cycle), 测试 220/220, Git 头文件全可编译, 核心文件 qcc 15/16 + v4 12/16

## 0BFBB420 (2026-08-13)

**Git 编译攻坚: hash-ll.h 卡死全解 + 镜像 struct 指针字段/DK 补全 + sizeof(*ptr)**

- 根因1: obj_macro_expand 不处理块注释 /* */ → 注释里撇号触发字符字面量分支吞掉后续 → hash-ll.h platform's 卡死. C+镜像加块注释原样保留 (内部不展开).
- 根因2: 镜像 sizeof(*ptr) 崩溃 (0xC0000005) — prim sizeof 分支不处理指针 deref → return -1 + token 错位. C+镜像加 sizeof(*ptr) → 指向类型大小.
- 根因3: 镜像 parse/typedef/匿名全局 struct 字段缺 while(tt[tk]==DK) 指针消费 → const char *name 的 * 不消费 → 字段循环死循环. 补 6 处 DK 循环 + typedef 匿名 fdflt 对齐 C.
- 根因4: prim() NK 分支 (数字字面量) 被 sizeof 修改误删 → 恢复.
- 验证: v1..v5 = 0BFBB420 (1-cycle), 测试 220/220, Git 头文件 (hash-ll.h/hash.h/git-compat-util.h/strbuf.h...) v4 全可编译.

# CHANGELOG — 启元 · 甲言

> 版本标识 = 自举不动点 SHA256 前 8 位（当前标准：**v2==v3==v4 三代一致**，v1 为 gcc 种子不要求相等）。
> 每个改动都必须同步 C 版与甲言版，重打不动点后登记。

## 24BC88D2 (2026-08-13)

**对象宏稳定化: 镜像显式递增 + 回退表达式宏收集 (保自举)**

- 镜像 obj_macro_expand 后置++下标 → 显式递增 (镜像 codegen 对 out[o++] 编译崩溃)
- 回退 obj_macro_collect pname 判断 (表达式宏 #define A (x) 收集破坏自举, 记档下一座山)
- 对象宏 (标识符别名) 宿主+v2 自宿主均工作, b_objmacro 回归
- 验证: v1..v5 = 24BC88D2, H1==H2 255/256, H2 219/220, 自宿主 H2 219/220, 测试 220/220

## 0D9C03E0 (2026-08-13)

**对象宏支持: #define A <表达式/标识符> 文本层展开 (Git hash-ll.h TAB 别名)**

- 宿主 + 镜像同步: obj_macros 表 + obj_macro_collect/expand (lex 前, 词边界, 串内/预处理行不换, 链式防循环)
- 数值宏保持 (数组维度/#if); 对象宏解决 #define A B 被注册成 0 的问题
- b_objmacro.c 回归 (TAB 别名链 A→B→C→42, typedef 别名, 数组维度, 负值)
- 验证: v1..v5 = 0D9C03E0, H1==H2 255/256, H2 219/220, 自宿主 H2 219/220, 测试 220/220

## 4DD38FB6 (2026-08-13)

**镜像同步 Git 编译能力: -D 宏定义 + #if 算术减法 (v4 可编译 Git)**

- 镜像 qcc_work.jy 同步宿主: -D NAME=VALUE 参数 + pp_eval #if X - 0 < Y 算术
- Git 试编译里程碑: 15/16 核心文件通过 (hex/strbuf/oid-array/strvec/date/path/environment/
  strmap/string-list/trace2/pretty/revision/commit/object/cache-tree), 唯一 dir.c 受 hash-ll.h
  宏别名区 (TAB 分隔 #define) 阻塞 — qcc 宏系统增强为下一座山
- 验证: v1..v5 = 4DD38FB6, H1==H2 254/255, H2 218/219, 自宿主 H2 218/219, 测试 219/219

## 4AAE562 (2026-08-13)

**Phase 2 标准库补齐第二批: strdup/strndup (Git 硬需求)**

- qcc_rt.c 注入运行时补 strdup/strndup (malloc + 复制, bump allocator 不释放)
- b_stdlib.c 回归测试扩展 strdup/strndup 断言
- 验证: v1..v5 = AAB7E411, H1==H2 254/255, H2 218/219, 自宿主 H2 218/219, 测试 219/219

## D551FFF3 (2026-08-13)

**Phase 2 标准库补齐第一批: strrchr/memchr/memmove/atoi/atol/strtol/isspace/qsort/bsearch**

- qcc_rt.c 注入运行时补 9 个纯计算函数 (qcc 自宿主实现, #ifndef __GNUC__ 块)
- 教训: qcc 对"强转指针+索引"嵌套 (如 ((char*)s)[i], (char*)base+j*sz) 编译异常
  → 必须先赋值局部 char* 变量再操作 (memchr/memmove/qsort 首版踩坑)
- b_stdlib.c 回归测试 (strrchr/memchr/memmove 重叠/atoi/atol/strtol 0x/isspace/qsort/bsearch)
- 验证: v1..v5 = d551fff3, H1==H2 254/255, H2 218/219, 自宿主 H2 218/219, 测试 219/219

## D5A037A8 (2026-08-13)

**审计 P0/P1 修复: dbl 数组 512→1024 + fn_static 体系补全 + build.ps1 1-cycle**

- dbl 数组: 镜像 dbl_hi/dbl_lo/dbl_used 512→1024 对齐 C 版 (dbl_n∈[512,1024] 溢出报错)
- fn_static 体系: 镜像补 fn_static_names[512][32] + fn_static_mark/fn_static_is + 函数定义处 static 检测
  + COFF 函数符号 scl=3 判定 (static/内建 → 局部符号, .o 头库不冲突)
- build.ps1: 2-cycle 验收 → 1-cycle (v1==v2==v3==v4==v5 = D5A037A8)
- 验证: v1..v5 = d5a037a8 五代全等, H1==H2 253/254, H2 全量 217/218, 自宿主 H2 217/218, 测试 218/218

## 89147EC3 (2026-08-13)

**自宿主 H2 全量对等收官：v4 (自宿主编译器) 的 -S 文本 → asm_zh 汇编 → 与 v4 直发 SHA 一致，217/218 + 1 跳过、0 差异**

- 镜像 qcc_work.jy 文本全量对齐宿主（编码相同但文本漂移的 15+ 处）:
  - 助记符: 取栈址→取址; 裸 `加64`→`加64 r0, r11`; 裸 `存字节帧`→`存字节帧 [r13+0], r1`;
    裸 `存栈索引`→`存栈索引 [r12+r14*8], r8`; 裸 `清零`→`清零 r2`
  - 位移格式: `[rbp+%d]`/`[rsp+%d]`/`[rip+%d]` → `[rbp%+d]`/`[rsp%+d]`/`[rip%+d]` (qcc printf 不吃 %+d, 输出无 + 号)
  - T_SR fallthrough: 镜像把 `右移` 幽灵文本多发 → 对齐宿主 (右移仅 T_??? 发)
  - 裸发射补 asm_emit: `逻辑右移 r8, 4` ×1, `取64 r0, [r10+k2*8]` ×1 (big 参数复制),
    `取址 r0, [rsp+0]` ×1, `存零 [r0], r3` ×1 (指针后置自增)
  - `.字串` 发射去 511 硬上限 (长字符串截断 600→511 → v4 文本少 89 字符, 对齐 C 版 for(*cc;*cc;cc++))
- 验证: v1==v2==v3==v4==v5 = 89147ec3 五代全等, 自宿主 H2 217/218 (v4 -S→asm_zh), H2 217/218, H1==H2 253/254

## asm_zh.jy 对齐 (2026-08-12)

**asm_zh 甲言版深漂移全量对齐：host asm_zh (C) vs v2 (qcc 编译 asm_zh.jy) 抽样 34/34 产物 SHA 一致**

- 补 5 个处理器: 存64 位移形式 / 存字节 imm 形式 / 存32rax 寄存器操作数 / 存浮 [rM] 泛化 / 浮取 新增
- 补 .段 指令 (data_vsize/data_raw) + NUM() 支持大写 hex (qcc %X 输出)
- 补 存字 / 逻辑右移 cl/imm 双形式 / 取64 [r13]/[r10] 寄存器编码
- write_pe 全量移植: IAT1@+8 + IAT2@+0x50 + ILT1@+0xD8 + ILT2@+0x120 + desc@+0x1A8
  + names@+0x1E4 (8 kernel32 + 16 msvcrt) + statics@+0x300 + heap counter 对齐
  + StackReserve/Commit 0x400000 + .段 vsize/raw
- call_iat IAT2@+0x50 公式 (`slot<8 ? 8+8*slot : 0x50+8*(slot-8)`) — 旧版全槽 8+8*slot, msvcrt 槽偏 8
- real_base 改取 .布局 data_base (对齐 C), 非 static 变量规避 qcc 静态跨函数读写错位
- 验证: 抽样 34 文件 host==v2 SHA 一致 (位域/浮点/scanf/静态/结构体/复合字面量全覆盖), CI 新增 asmzh job

## 02142A5D (2026-08-12)

**H2 全量对等收官（qcc -S → asm_zh 汇编产物与直发 SHA 一致，217/218 + 1 预期跳过）：**

- 根因一类：直发裸发射缺 asm_emit 文本 → -S 文本缺指令 → asm_zh 少字节/分支位移差 N 字节（症状：`0x68` 入口点低字节不同、`e9/0f84` 位移普遍差 3/4）
- `存64 [rbp+disp], r0`（emit_scanf 参数数组）：asm_zh 只认 [rax]/[rbx] 无位移 → 静默丢弃，补 rbp 位移形式
- `存字节 [rbp+disp], imm`（字符串字面量初始化 4 连）：asm_zh 只认 [rbx],al → 丢弃，补 C6 /0 imm8 形式（disp8/disp32 按范围）
- 16 位存储裸发射 6 处（cg_mem_frow==2 / esz==2 ×4 / peszp==2）：补 `存字rax bx` + rex(0,0,0,0)，与 fsz==2 站点统一为 `40 66 89 18`
- peszp==1 char 存储补 `存字节rax bl`；peszp==2 左移补 `左移 r11, 1`
- movsd 系裸发射 18 处（9 load + 9 store）：补 `浮取 xmm0, [r0]` / `存浮 [r0], xmm0`；asm_zh 新增 `浮取` 处理器、`存浮` 泛化 [rM]（原只认 [rbx]）
- 位域 RMW 回写 `存32rax r10`：asm_zh 硬编码 ebx → 解析寄存器操作数；bf_shl_imm 补 `左移 r%d, cl` 文本
- 镜像 qcc_work.jy 同步以上全部 + 补 case-12 double* 解引用分支（镜像此前当 8 字节整型读）与 pesz 无条件覆盖对齐宿主
- 验证: v1==v2==v3==v4==v5 = 02142a5d42858159 五代全等, H1==H2 253/254, H2 全量 217/218 (差异 0), 行为断言 218/218

## AEC60F44 (2026-08-12)

- scanf 变参输入 builtin (%d/%x/%c/%s) + run_tests stdin 注入 (@EXPECTED in:)
- QEMU CI (脚本路径参数化 + ci.yml qemu job) + Gate5 收尾 (Tensor 池版本链 GC, kernel_v56 GC-PASS)
- 前期: stk_top 堆修复/parse_base/双指针/var_lookup/extern 诊断/宏表 4096/ISR iretq/pesz 遮蔽 等
- 验证: v1==v2==v3==v4==v5 = aec60f44045b75f6 五代全等, H1==H2 254/254 (Windows+bin), 行为断言 218/218

## D1CF1CB7 (2026-08-11)
**Phase 2-3 Compound Literal (C99 (T){...})：**

- 标量/struct/数组三种 compound literal 路径（cast 分支 `)` 后 FK → compound_literal）
- struct: 保存 cast tag 名 → st_find → var_struct → brace_fields
- 数组: `(T[N])`/`(T[])` 后缀解析 → var_array → brace_arr_init（dims 自动推断）
- 标量: 直接返回 `{}` 内表达式值（C99 语义：标量 compound literal 是值非地址）
- 匿名临时变量 `_cl<N>` + cl_blk 块挂载机制
- 宿主+镜像同步，**v1==v2==v3==v4 = d1cf1cb7 FIXPOINT**，宿主 vs v4 SAME
- 新测试: regress_compound_scalar/struct/array.c

## EB36E120 (2026-08-11)
**Phase 2-3: _Bool + inline + enum 维度完整落地：**

- **_Bool**: kw 关键字 + 16 处类型识别全覆盖（is_char/fsz/cpe/e_char/pis_char/ifuns/g_is_char）
- **inline**: kw 加 VK 修饰符（函数定义自动消费）
- **enum 维度**: `int a[MAX]`（MAX=enum 常量）局部+全局数组
- **关键**: 逐个加回（每步自举验证）→ 全部收敛，修正"布局敏感=一次性大改瞬态"
- **v1==v2==v3==v4 = eb36e120 FIXPOINT**，宿主+v1+v4 三代全过新测试
- 新测试: regress_bool / bool_arr / inline / inline2 / enum_dim

## B27D0D47 (2026-08-11)
**BLOCKER-1 布局敏感根因根治 + Phase 2 Designated Initializer [idx]=expr：**
- **BLOCKER-1 根治**：`var_codegen_visible()` parse 阶段对全部变量返回 true → 跨函数同名变量泄漏 → ndbl[] 误标 → codegen 差异（= "布局敏感"的根因）
  - 修复：parse 分支改 `i >= parse_base`（一处根修覆盖全部 lookup 函数；全局 is_static=1 不受影响）
  - 宿主+镜像同步 → **v1==v2==v3==v4 = b27d0d47 FIXPOINT**（宿主/自举完全对齐）
- **Phase 2**: C99 `[idx] = expr` 数组下标设计器（支持多维/乱序/设计器后游标续）
  - 新测试: regress_desig_idx.c（一维）+ regress_desig_idx2.c（多维）
- QA-1: 最终写 exe 加 fflush+ferror 检查（截断不再静默成功）
- QA-5: run_behavior.py 加 sys.exit（门禁真正上锁）+ build.ps1 接退出码

## 1744556F (2026-08-10)
**镜像同步 Gate 9 裸机适配（新不动点）：**

- 宿主+镜像同步: bare_metal 标志 + read_file→内存(BIN_SRC/BIN_RT) + 产物→内存(BIN_OUT) + emit_print bin分支(printf→串口)
- __bare__ 参数触发裸机模式 (main 检测), Windows 编译 (bare_metal=0) 不受影响
- 验证: v2==v3==v4=1744556F (945047B), 全量 H1==H2 180/180
- 裸机编译器 (自举产物) 现已具备完整 I/O 适配 → Gate 9 桥头堡编译器侧完成

## E3CCCF5D (2026-08-10)
**函数指针类型 cast 解析修复（内核工具表解锁）：**

- **根因**：cast 解析不处理 `(type (*)(args))expr` 的 `(*)(args)` 部分 → fnptr cast 求值为 0 → 间接调用跳到地址 0/41 挂起（曾被误判为"bin 模式间接调用 bug"）
- **修复**：cast 类型解析跳过 `(*) (args)` 到类型结束 `)`（fp_d 深度从 1 开始，覆盖 `(*` 的括号）
- **实证**：kernel_v50 FNPASS（5 种变体：局部/字面量/内存槽 cast 调用全对）；kernel_v54 真函数指针工具表 TOOLS-PASS [PASS]
- **镜像同步** + 新不动点 E3CCCF5D，全量 H1==H2 180/180
- **另发现**（Windows 独立问题，已记录）：`int x = (int)f` 在 Windows 模式恒 0（fn_patch 补丁路径待查），bin 模式正常

## 87EB41AB (2026-08-09)
**#7 printf %08x/%#x 实现（host+mirror 同步，新不动点）：**

- **%#x/%#X**: '0x'/'0X' 前缀（'#' flag 从"跳过"改为置位 sc+260）
- **%08x/%0Nx**: 宽度零填充（'0' flag 置位 sc+264 + 宽度填充逻辑）
- **实现**：新 emit_hex_prefix_pad helper（数 hex 位数→pad=W-len-前缀宽→零/空格填充→前缀→digits）；%x/%X 处理器接入
- **两个自举陷阱**（mirror 编译时发现）：
  1. mirror 的三元 `upper ? 'X' : 'x'` 生成坏代码（v2 崩溃 0xC0000094）→ 改 `若/否`
  2. mirror 误编译**单行** `若 (upper) { 长语句链 } 否 { }` → 改多行；但运行时分支仍与 host 字节不一致 → **最终方案：helper 传前缀字符字面量** `emit_hex_prefix_pad(lfmt, 0, 'x')`，host/mirror 字节一致
  3. mirror emit_fmt_loop 的 lhash/lzero 标签变量必须显式声明（未声明=未定义=0→label 冲突）
- **验证**：v2==v3==v4=87EB41AB，fmt_hex 程序 H1==H2 字节一致，全量 H1==H2 180/180
- **新增回归**：regress_printf_hex.c

## A5AE7D39 (2026-08-09)
**缺陷批量清零: #5 ftell / #11 未知字符 / #2 func_tbl / #13 TS（新不动点）：**

- **#5 BUG-12**: read_file 的 ftell 显式 `sz < 0` 检查（原隐式靠 sz>0 兜底）——host+mirror 同步
- **#11 BUG-5**: lexer 未知字符不再静默丢弃——计数并在 lex 结束报 `[WARN] lex: N 未知字符被忽略`（host switch default / mirror 择缺 同步）
- **#2**: func_tbl 1024→2048（**str_tbl 保持 1024**：实测 967 字符串 < 1024 未满，扩 2048 使 4MB 静态打破自举布局——已记档不扩）
- **#13**: TS 262144→524288（镜像自举容量翻倍）
- **#10**: bin_test.c 是裸机内核（写 VGA/cli/hlt），`@EXPECTED exit:0` 错误导致 CI 行为断言必崩——改 `exit:nonzero`；run_tests.py 启动清僵尸 `*_H1.exe` 进程
- **验证**: v2==v3==v4=A5AE7D39（904465B），全量 H1==H2 179/179

## 7CDFCFC5 (2026-08-09)
**enum 家族修复: 负值常量 + 全局变量声明（缺陷 #1 攻坚，宿主+镜像同步）：**

- **根因1（挂死）**：顶层/typedef-enum 两处处理器只认 `= NK`，不消费 `-`（MK token）→ `RED = -2` 卡死死循环；且无 tk0 安全守卫（blk() 版有，另两处没有）
- **根因2（值错）**：`e_lookup` 用 `-1` 作"未找到"哨兵 → 负值常量 RED=-2 被判未找到 → 当普通变量用（值 0）。哨兵改 `0x80000000`（INT_MIN 在 enum 里实际不可表达），两处调用点 `>=0` → `!=哨兵`（含 switch case 标签）
- **根因3（崩溃 0xC0000005）**：顶层 enum 处理器遇 `enum Color g_color;`（无常量体）直接 continue → **吞掉变量声明** → g_color 未注册 → 运行时写地址 0。修复：无常量体回卷 `tk = en_save` 落到全局声明分支
- **验证**：v2==v3==v4=7CDFCFC5（901873B），5 探针 H1==H2 字节一致，全量 H1==H2 179/179
- **新增回归**：regress_enum_neg.c（负值+typedef负值）、regress_enum_global.c（全局变量±初始化器）

## B35E9A77 (2026-08-09)
**BUG-3 修复: 无符号大整数解析溢出 UB（严格审计 #4，宿主+镜像同步）：**

- **根因**：`pp_def_parse` 与 lexer 宏数字累加用 `int`，`#define BIG 3000000000` 累加时**有符号溢出 = UB**（C 标准：溢出未定义，行为碰运气）
- **修复**：两处累加器 `int v` / `int mval` → `long long`（host `qcc_x86.c` 与 mirror `qcc_work.jy` 逐字同步），`*val = (int)(neg ? -v : v)` 显式截断——行为从此确定而非偶然
- **验证**：v2==v3==v4=B35E9A77（901386B，codegen 不变=纯解析侧修复），全量 H1==H2 **177/177**，宿主+v2 `_ubig2.c` 产物字节一致、rc=0
- **新增回归**：regress_ubig.c（#define 十进制/十六进制大字面量一致性）
- 注：b() 4MB 容量守卫仍在源码中（曾疑致 10 测试超时，本次 177/177 实证无回归）

## A16AC67F (2026-08-09)
**enum 常量注册修复 + 语言特性摸底（union/free/extern/scanf）：**

- enum 常量体 {A,B=5,C} 从未解析 → 常量未注册 → 使用崩溃；修复 was_enum+FK 解析+e_reg 注册
- 教训: else tk++ 无条件推进跳过 } 吞 token 挂死 → tk0 安全守卫
- union/free: 正常, 锁回归 regress_union.c / regress_free.c
- extern: 同文件声明+定义不支持 (多文件模型OK); scanf: 运行时未实现 — 已记录
- 验证: v2==v3==v4=A16AC67F, 全量 H1==H2 174/174

## FA9CDF0D (2026-08-09)
**BUG-NEW-1 修复: 指针参数后置自增步进错（实测复验审计发现，新不动点）：**

- **根因**：`var_param` 指针参数 p_esz 硬编码 4（元素宽只存 arr_esz）→ `char* a` 的 `a++` 步进 4 字节（应 1）
  → 字符串遍历 `while(*p){p++;}` 全错。宿主/v1/v2 全中招
- **修复**：node-23/26 step 逻辑 **arr_esz 优先（参数）/ p_esz 次（局部）**；不改 var_param（宽修复曾致 v1 编镜像崩）
- **验证**：v2==v3==v4=FA9CDF0D，宿主+v2 `f("abc")[1]` 均正确
- **新增回归**：regress_ptr_param_inc.c（a++ 解引用 + strlen 风格遍历）

## 60ACEF3D (2026-08-09)（bin_mode C3；6FD5AA72 的 b() 守卫因 10 测试超 4MB 容量回退, 容量问题已记录）

**bin_mode C3: 裸二进制输出端（审计 P0#1 三步全落地）：**

- C3a: 输出端 bin raw writer（bin_hdr 前缀 或 代码@0x1000 + padding + heap/IAT/静态槽 + jmp .）
- C3b: 生成循环 bin 变体（data_rva_base 动态迭代 8 次稳定）
- **验证**：v2==v3==v4=60ACEF3D，H1==H2 172/172，v2 -bin 产物 17154B 与宿主同尺寸
- 注：v2 -bin 数据区与宿主仍差 0x41（布局差异，精修待后续）
- 实测复验审计发现 BUG-NEW-1（指针参数自增后解引用，宿主/v1/v2 全中招）—— 待修

## 4388B6F1 (2026-08-09)
**字节全局bug根治 + bin_mode C1/C2（H1==H2 172/172 全绿）：**

- **🔴 字节全局bug根因**：镜像 lexer **漏了 `否则`→else 映射**（只映射 `否`，宿主是双关键字一起映射）
  → `字节` 行的 `否则若` 在 v2 里不是 else-if → 词法映射自不一致 → 全局 `字节` 变量 codegen 崩
  （局部正常/字·char 正常/全局字节崩，边界精确刻画）
- **修复**：镜像 L2512 补 `|| 否则`（一行）。新增回归：regress_byte_global.c
- **bin_mode C1**：镜像补 `-bin` 参数 + `bin_hdr` 全局（字版绕字节全局bug）+ `__asm_byte`/`__asm` 内建
- **bin_mode C2**：裸机 codegen 同步（prologue 三态 `_start`/`__isr_`/正常 + bin_no_params + ginit 在 _start + 跳过 CRT + 补丁基址 0x104000）
- **验证**：v2==v3==v4=4388B6F1，H1==H2 172/172，v2 -bin 不再崩
- **审计修复**：BUG-8(1u<<bw)、BUG-2(realloc NULL)、BUG-11(malloc NULL)（宿主+镜像同步）
- 注：bin_mode C3（裸二进制输出端）未完成，下批

## DEC51802 (2026-08-09)
**取地址/强转基址索引修复：case-14 读写双路径通用基址分支（H1==H2 171/171 全绿）：**

- **根因**：`(&buf[0])[2]` / `((char*)&buf[0])[2]` 两版 0xC0000005 崩 — case-14 只认 15/14 嵌套、
  off>=0 变量、pointer-param 三类基址，node-11（取地址）无分支 → load_param_val(空名) 垃圾指针
- **读路径**：else 分支加 is_gen(node-11/空名) 检测；元素宽从取地址子节点算（case-14→var_esz(数组名),
  var→var_esz）；cg 基址拿地址；**保存/恢复 cg_no_deref**（case 11 内部会清标志 → 存储曾写进"值"地址）
- **写路径**：pointer-param store 前加通用基址分支；**RHS 弹出移到 cg 之后**（cg 会覆盖 r3/r11）
- 新增回归：regress_cast_index.c（读写双路径+偏移基址）
- **验证**：v2==v3==v4=DEC51802，H1==H2 171/171 全绿
- 教训：手写编译器优先覆盖"直接索引"，"取地址再索引"是空白区；探针三变体一测定位

## D5A96E9D (2026-08-09)
**短指针宽度家族收官（H1==H2 170/170）：case-10 短写 + is_short + 数组 esz + 步进 + 5 处字存储**

- **case-10 直接解引用存储 pe==2**（`*(short*)ptr=v` 原存 4 字节污染相邻）+ 镜像普通 short* 声明补 is_short
  （batch-2 的 is_short 误加在 fnptr 路径恒 0 无效）
- **node-23/26 指针步进 p_esz 优先**（原 arr_esz=0 → int*/short*/double* p++ 步进=1，08-06 修 char* 副作用）
- **镜像数组 esz 补 is_short**（`short arr[4]` 元素 4→2）+ 5 处数组元素写站点补 66 89 字存储
- 新增回归：regress_short_ptr_store.c / regress_ptr_step.c
- **验证**：v2==v3==v4=D5A96E9D，H1==H2 170/170
- **禁点结论推翻**：case-10/14 区域实测可安全插入（STACK_PAD 解药），仅全局区仍布局敏感

## EDD810EB (2026-08-08)
**H1==H2 全量攻坚三连（164/167→167/167）：attribute 吞噬 + parser 后缀链 + lea disp8**

- 第3批：镜像缺 `__attribute__` 词法吞噬（bin_test 挂死根因）→ 54A07F01
- 第4批：**prim() 括号/强转后缀链缺 PP/MM → `(*p)++` 被吞** → fn_macro 展开空 → 235B 空壳
  （宿主镜像都中招）+ case-12 补 cg_no_deref → D524D3E1
- 第5批：镜像缺 08-03 lea `[rsp+0]` disp8 修复（H1!=H2 差 5 字节）→ EDD810EB
- 新增回归：regress_pptr_postinc.c
- **验证**：v2==v3==v4=EDD810EB，H1==H2 167/167
- 教训：全量 H1==H2 此前从未真正跑过（只跑小样）；重复代码最危险（三后缀链本应相同实缺分支）

## 9900de15 (2026-08-07)
**匿名全局 fnptr 字段 + static typedef struct 变量（host+v1 180/180 全绿）：**

- **C源+镜像匿名全局结构体循环补 fnptr 字段解析分支**：该循环原缺 (*cb) 处理 → '(' 不被消费 → 解析死循环（host 编译挂起 60s）。修：移植 fnptr 字段分支（fnptr 数组/参数表跳过/frow=8）。
- **static typedef struct 局部变量（C源+镜像）**：两层 bug：① static LN b 解析时 static 后的 typedef 类型名 LN 被当变量名（ltd_si 只算首 token）→ 补 2nd-token typedef 重算（含 tdi_fnptr_v/tdi_fdbl_v）；② 注册走 var_static → int → 改 var_static_struct；③ = {...} 落进 Nc(decl,expr()) → 加 brace_fields 进 ginit。
- 新增 2 回归测试：regress_anon_struct_fnptr / regress_static_typedef_struct。
- **验证**：v1==v2==v3=9900DE15，host+v1 180/180，multifile 6/6，sqlite3 OK，fuzz 60 轮 0 差异 0 拒绝。

## da5bf647 (2026-08-07)
**结构体指针字段全家桶 + fnptr 字段支持 + fuzz 生成器防爆（host+v1 178/178 全绿）：**

- **指针字段 frow=1 → frow=8（C 源 + 镜像，5 处）**：struct 指针字段注册 frow 传 1 → brace_fields 判 `frow2>0 && fsz2>frow2` → 指针字段被当数组字段 → `b.next = &a` 走 case-14 嵌套基址字节存 → 递归结构体 `struct LNode b = {4, &a}` 的 next 存 0x80 垃圾 → q->next->v 崩。修：所有指针字段注册点统一 `fptr ? 8 : 1`（本地类型定义/全局 struct/typedef 匿名/typedef 带标签/匿名全局）。
- **typedef 结构体局部变量 brace 初始化（C 源 + 镜像）**：`LN b = {4, &a}` 原落进 Nc(d,expr()) — expr() 不能解析 '{' → 字段从未写入。修：加 `ltd_si >= 0 && !is_ptr && FK` 分支走 brace_fields。
- **匿名全局结构体 brace 初始化（C 源 + 镜像）**：`struct {...} b = {4, 0}` 的 `= {...}` 被 while-skip 整体跳过。修：注册后检测 `= {` 走 brace_fields 进 ginit。
- **静态结构体指针字段读取缺 deref（C 源 + 镜像）**：fsz==8 且 fty 为 struct 索引（非 -2/-3）时 rax 停在字段地址 → `g1.next` 读到 .data 地址。修：`fty >= 0 && stypes[fty].sz != 8` 也 mov_reg_mreg64。箭头 struct-typed 指针同理。
- **fnptr 单字段 frow=1（C 源）**：`struct S { int (*cb)(int,int); } s = { add }` → frow=1 触发数组路径崩。修：单 fnptr frow=8 + 本地类型定义分支补 st_field_ty(-2) 标记。
- **镜像缺 fnptr struct 字段解析分支（4 个字段循环）**：`int (*cb)(int,int)` 字段在镜像里 '(' 不被任何分支消费 → 解析死循环（v2 编译挂起）。修：从 C 移植 4 个 fnptr 字段分支（union 检查/fnptr 数组/参数表跳过）。
- **fuzz 生成器 fnptr 调用排除递归函数**：`fp(rf1)` 传大参数 → rf1 指数递归爆炸 → v2 运行超时误报差异（gcc 同样会挂）。修：fnptr 场景排除 rf*。
- **Gate-1 sqlite3.o 精确 gcc 参数**（补记忆缺口）：`gcc -O2 -DSQLITE_THREADSAFE=0 -DSQLITE_OMIT_LOAD_EXTENSION -c` + chkstk stub 链接。
- **新增 4 个回归测试**：regress_typedef_ptr_brace / regress_fnptr_brace / regress_anon_struct_brace / regress_local_typedef_ptr。
- **验证**：自举 v1==v2==v3=DA5BF647，host+v1 178/178，multifile 6/6，sqlite3 OK，fuzz 100 轮 0 差异 0 拒绝。

## c129a754 (2026-08-07)
**镜像/源分歧深挖第三轮: expr_is_double + 字符串表满检查 + DCL-MISS 严格报错（host+v1 173/173 全绿）**

- **镜像缺 expr_is_double（C 源有）**：`(int)` 转换 double 表达式（含 double-returning 调用/fnptr/表达式 callee）——镜像只在 `ndbl[ce]` 时走 node 19 真截断，缺 `expr_is_double` 覆盖。补函数（放 arr_base_node 之后防前向引用）+ cast 处理 `|| expr_is_double(ce)`。新增回归 regress_int_cast_double.c
- **镜像字符串字面量表满检查缺失**：str_cnt>=1024 时 C 源 abort，镜像越界写 str_tbl。补 [STR-OVERFLOW] 检查
- **镜像 [DCL-MISS] 用 var_offset 兜底**：C 源已改严格报错（parse 漏注册是编译 bug，杜绝 [rbp+正偏移] 毁帧），镜像未同步。对齐为 var_lookup<0 → [DCL-MISS] + return
- fuzz 生成器加 double 函数 + `(int)` 转换场景
- 验证: v1==v2==v3=C129A754, host+v1 173/173, multifile 6/6, sqlite3 OK

## f40326df (2026-08-07)
**技术债清理：镜像/源结构对齐 + 静态数组元素按值传参别名 bug + extern 检查对齐（host+v1 172/172 全绿）**

- **静态结构体数组元素按值传参别名 bug（C 源+镜像）**：case-4 `nt==14` 分支的 `!var_isstatic(an)` 排除静态数组 → 元素走"留地址"捷径 → 被调方修改影响原数组（gcc 按值 3 vs qcc 100）。去掉排除，静态数组元素走 bigarr 拷贝
- **fn_macro_expand_to 结构对齐（镜像）**：全局缓冲（g_mout/g_mcap/g_mo/g_m_self）→ C 源 5 参数版本（outp/o/cap/self_fmi），tmp 缓冲 2048→8192 对齐。消除镜像/源结构性分歧（单份维护）
- **镜像 stc_disp 补 extern 无定义检查**（对齐 C 源 coff_static_disp 非 coff 分支）
- fuzz 生成器再加静态数组元素传参+被调方修改场景
- 验证: v1==v2==v3=F40326DF, host+v1 172/172, multifile 6/6, sqlite3 OK, fuzz 150 轮 0 差异 0 拒绝

## 3ce8c2a9 (2026-08-07)
**Gate-1 sqlite3 混合链接打通 + 镜像/源分歧深挖修复（host+v1 172/172 全绿，fuzz 200 轮零差异零拒绝）**

- **Gate-1 sqlite3 混合链接**：qcc 编调用方 `_g1_main.o` + gcc 预编 sqlite3 合并版 + jyld 混合链接 → `_g1_sqlite3.exe` 打印 "sqlite3 OK" exit 0。三个链接器根因：① COFF 节对齐（`.rdata` 需 32 对齐，`movdqa` 静态读崩）；② `__imp_X` 引用不重定向到 thunk（qcc 间接调用须指 IAT 数据槽）；③ k32 thunk 预注册必须在 `out_len` 预留前（否则 CRT/thunk 覆盖末函数尾部）
- **qcc 调用点 Win64 ABI 16 字节对齐**：`fn_frame` +8 → 基帧 rsp≡0；调用点 `shadow_pad` 奇偶补齐（sret/user/fnptr 三路径）
- **镜像修 5 处 var_isstatic 缺失**（C=38/mirror=38 已对齐）：cg_f t==1 int 静态 / case-4 bigarr（`else if nt==14` + `arr_sz/p_esz` 守卫）/ case-10 arrow double 字段写 + 非结构体指针写 / case-15 is_arrow&&s<0
- **C 源 4 个 big struct 传参链 bug**（fuzz 扩展生成器后抓出）：cg_f t==15 缺 var_big_param / case-4 bigsz 检测误排除静态结构体 / case-10 arr[i].field double 存储用 push_r 压 rax 存垃圾 / case-15 var_big_param 分支缺 st_field_2d_setup（数组元素误 movzbl 读 8 位）
- **杂项**：宏区 `[dbg2]/[dbg3]`/`_expanded.txt` 调试残留清除；pp_read_file 4MB include 上限（镜像原 1MB）；msvcrt IAT 8 对齐；fuzz 生成器扩展 big struct/静态结构体场景
- **验证**：三代自举 v1==v2==v3=3CE8C2A9；host 172/172 + v1 172/172（新增 regress_deep_static_bigparam.c）；multifile 6/6；sqlite3 OK；fuzz 200 轮 0 差异 0 拒绝

## b16086c8 (2026-08-07)
**镜像缺口闭合：read_file 文件级 UTF-8 BOM 跳过同步到 .jy 镜像，新不动点 b16086c8（170/170 行为断言全绿）**

- **背景**：406c611（08-06 18:02）在 C 版 read_file 加了文件级 BOM 跳过（EF BB BF），但当时**未同步 .jy 镜像**——镜像只保留了行级处理（s[0] 逐行剥 BOM）
- **镜像缺口**：带 BOM 的源文件（`unsigned 比较 + printf` 场景）经自宿主 v2 编译时，文件级 BOM 未被跳过 → 首个 token 坏 → main 被吞 → 编译产物无 main 崩溃；C 版正常（已有文件级修复）
- **修复**：qcc_work.jy read_file 补文件级 BOM 跳过。镜像用**嵌套 if 而非 && 链**（qcc 对复杂条件链生成"自比较"错码，lexer 同款注释）；**循环移位替代 memmove**（memmove 在自宿主下未内建）
- **验证**：三代自举 v1==v2==v3=B16086C8；行为断言 170/170 全绿（新增 regress_utf8_bom.c）；build.ps1 期望哈希同步更新
- **教训**：C 版修复后必须立即回灌镜像并重打不动点——本次是 fuzz/带 BOM 输入抓出的镜像缺口

## a237624e (2026-08-06)
**PE .text/.data 重叠修复（fuzz 抓出）+ fuzz 测试体系：新不动点 a237624e（169/169 + 多文件 6/6 + 四核 H1==H2 全绿，fuzz 1100 轮对比 gcc 零差异）**

- **新增 scripts/fuzz_qcc.py**：随机生成 C 子集程序（struct/数组/ll/double/控制流/printf），qcc_x86 vs gcc 输出+退出码对比。审计 P1a 落地
- **fuzz 抓出真 bug（PE 重叠）**：特定程序（struct double 字段 + %.1f + 数组 + while 组合）产出无效 PE（WinError 193）
  - 根因：稳定循环在 pass-2 cp 适配基址时 break，但 `gen_final=1` 最终代与稳定循环的代有细微状态差异（call 帧分配 push/sub 变体、RIP 位移编码切换，实测 +11 字节）→ 最终 cp 越过 data_rva_base → .text（0x1000..0x8000）与 .data（0x7000）重叠
  - 修复：最终代后复查越界，越界则提高基址静默重稳定 + 截断重发最终代（-S 文本只留一份）；C/jy 双版
- **生成器防误报**：struct 字段复用同一名字、函数实参按 arity、初始化全部读取元素、char 值限 0..127（qcc 的 char 是 unsigned 约定，实现定义差异已记录）
- **已知镜像缺口（记录）**：.jy 自宿主编译器 double 字面量/字段存储崩溃（`double d = 3.5` 即崩，基线存在，C 版正常）

## ebd2b49f (2026-08-06)
**镜像缺口闭合：GEN1==GEN2==GEN3 全等恢复（P0 修复）**

- **根因**：`.jy` 的 `ll_ext32` 助手定义在节点表（nll/nuns/nt/nn，1034-1517 行）**之前** → 自宿主编译时 `var_lookup` 看不到后声明的数组/指针表 → `nll[rhs]`/`nt[rhs]` 落入指针参数路径、基址/指针加载缺失 → movsxd 发射路径在自宿主编译中从未被执行 → v2 处理 `long long a=0` 编译期崩
- **修复**：把 ll_ext32 移到节点表声明（1517 行）之后 → 数组/指针访问恢复正确 → 全量 ll_ext32 调用点（case-7/10/14/15 + 64 位算术/移位/按位/比较）全部安全回灌镜像
- **验证**：v1==v2==v3=**EBD2B49F**（三代逐字节全等恢复）；169/169 行为断言 + 多文件 6/6 + 四核 H1==H2 全绿；regress_ll_neg 经自宿主 v2 编译运行 PASS
- **教训**：自宿主镜像中，新函数引用全局表时必须放在表声明之后（前向引用会静默错编）；gdb 抓崩溃点确认 movsxd 发射路径从未被自举执行
- **已知镜像缺口（记录）**：静态 struct 的 double 字段经 printf 求值缺失（`g.d` 作 %f 参数），基线与本轮均存在，C 版正常

## b3cf23ca (2026-08-06)
**静态 struct 赋值 + long long 负值符号扩展：新不动点 b3cf23ca（169/169 + 多文件 6/6 + 四核 H1==H2 全绿）**

- **静态 struct 值赋值修复**：`var_static_struct` count==1 误标 arr_sz=1 → `var_small_struct` 拒认 → 静态 struct 读写退化成 32 位/LEA（g=s 值错、s=g 垃圾、大 struct 崩 0xC0000005）；改 `arr_sz=(count>1)?count:0`。拷贝分支静态目标/源地址用 `mov_rax_rip64` 取值 → 改 `lea_rax_rip` 取址
- **long long 负值符号扩展**：int RHS 存 64 位槽缺 movsxd → `long long v=-7` 变 4294967289；新增 `ll_ext32` 助手，case-7 声明初始化 / case-10 赋值 / case-14 ll 数组元素 / case-15 ll 字段 / 64 位算术·移位·按位·比较 全路径调用
- **逗号声明 ll**：`long long a=7, b=-3;` 第二变量 was var_offset → 存32；补 var_ll + 数组 esz 8 字节
- **全局 ll 数组**：g_esz 补 is_ll → 8 字节元素 + is_ll 标记；全局常量 .data 写入补 8 字节符号扩展
- **struct 数组元素 8 字节**：case-10 守卫 `>8`→`>=8`（原走标量 → 存元素地址）；静态数组元素作值 `is_struct_elem≤8` 解引用
- **根节点 256 函数上限**：Nc 在 n255 满后静默丢弃 → qcc_work.jy 加一个函数即丢 main；新增 `fdef_list` 扁平函数表（parse 记录 + gen_code 遍历）+ func_tbl 512→1024
- **镜像缺口（记录）**：ll_ext32 调用点全部组合进 .jy 自宿主后 ll 崩（单点 PASS、组合崩）；镜像保持 fdef+p1+p2+p3h（助手函数无调用点）。C 版全量；v1（宿主）与 v2（自宿主）因缺口可能不同，不动点取 v2==v3
- 新增回归测试：`regress_static_struct_assign.c`、`regress_ll_neg.c`
- 详见 memory/construction/20260806_1400_struct_assign_h1h2_fix.md

## f2dc029b (2026-08-06)
**struct 数组元素赋值 + 字段数组地址衰减：新不动点 f2dc029b（167/167 + 多文件 6/6 + 四核 H1==H2 全绿）**

- **struct 数组元素赋值** `班级[j] = 班级[j+1]`：case-10 新增整结构体逐块拷贝路径（cg_struct_copy 助手，8/4 字节分块）
  - **守卫**：仅当 LHS 是直接 `arr[i]`（基为名字节点 nt==1）；`tbl[0].name[0]='X'` 是字段链，不能当整结构体拷（probe_sg 崩 0xC0000005 → 修复）
- **struct 值初始化** `学生 s = 班级[j]`：case-7 声明+初值走逐块拷贝（含源为数组元素/表达式时 cg_no_deref 求址）
- **字段数组地址衰减** `a.姓名` 作函数参数：case-15 fsz>8 字段 → lea 地址 + cg_mem_frow（原 32 位读当 int 崩）
- **H1==H2 关键修复**：cg_struct_copy 缺 asm_emit 文本 → -S 缺 `mov [rbx],rcx`/`add rbx,8` → 四核验证 route_learn 抓出；asm_zh 新增 `存64 [r3],r1` + `加即64 r64,imm` 助记符（C/jy 双版）
- **清除历史债**：b9c0a7f 的 `零扩展字` 处理多一个 `}` → asm_zh.c 源码编译不过（.exe 一直是旧二进制）；修复后源码可零警告重建
- C/jy 双版（qcc_work.jy 镜像 case7/10/15 + asm_zh.jy 镜像）；三代自举 + 167/167 + 多文件 6/6 + 四核 H1==H2 全绿

## 7186a7f0 (2026-08-06)
**struct long long 字段（64 位读写）：新不动点 7186a7f0**

- struct 字段解析加 `long long`（fsz=8, frow=8）+ fll 标记（ftypes=-3）——此前 fsz 默认 4，LL 字段错/字段名丢失
- 字段读 64 位化：箭头 ptr->field / static struct / 本地 struct 字段（fty==-3 → mov_reg_mreg64）；字段写 fsz==8 已 64 位
- 验证：负值 LL 字段 / LL 数组字段 / sizeof(char+LL)=16 / 箭头访问 全 PASS（C/v1 双端）
- **教训**：jy 镜像必须单处逐步加（上次批量脚本 patch 溢出 [PATCH-OVERFLOW] 16384；本次只改 struct Name 主路径 + 字段注册 + 字段读 3 处 → v1 稳定）
- C/jy 双版；三代自举 + 133/133 + H1==H2 133/133；种子 qcc_7186A7F0_seed.exe

## 17e8c484 (2026-08-06)
**volatile 关键字支持（内核前置）：新不动点 17e8c484**

- kw 表加 volatile（类型修饰符，当普通 VK 跳过——语义同 int，无内存屏障）
- 修复 volatile int/全局/指针：此前 volatile 未识别为关键字 → 当变量名 → 输出垃圾/段错误
- C/jy 双版；三代自举 + 133/133 + H1==H2 133/133；种子 qcc_17E8C484_seed.exe

## 22d3df9f (2026-08-06)
**struct sizeof 对齐填充：新不动点 22d3df9f（ll_rest 16/16 全绿）**

- st_field_sz_r 加字段对齐：对齐单位由 frow（元素/行大小）推导（frow>=8→8, >=4→4, >=2→2）——`struct{char;int}` 从 5 变 8
  - 数组字段 frow=元素大小（char[16]→1, int[4]→4, double[2]→8）
- stypes 加 algn（最大对齐）；struct 总大小 round up 到 algn
- 字段偏移 pad 到对齐 → 字段访问 st_off 自动一致
- **关键验证**：struct 布局改动**不像 switch 那样破坏 v1**（qcc_work.jy 内部 struct 布局改变但 C/jy 镜像一致 → v1 稳定）——ll_rest 16/16 + 行为测试 19/20（C/v1 双端）
- C/jy 双版；三代自举 + 133/133 + H1==H2 133/133；种子 qcc_22D3DF9F_seed.exe

## ee0755a8 (2026-08-06)
**指针自增 step 修复 + switch fall-through 尝试 + %X 大写：新不动点 ee0755a8**

- **指针自增 step 修复**（行为测试挖出）：case 23/26 用 `p_esz`（槽大小 4）当步长 → `char* a` 的 a++ 跳 4 字节 → 循环只走 1 次（strcmp 返回 60）；改用 `arr_esz`（元素大小 1）
- **switch fall-through 尝试**：if-else 链改并列 if 方案 → 累积 OR 链 O(N²) 膨胀 3 倍（v1 2.3MB）；改 _swm 标志变量 O(N) → **但生成 v1 编译任何输入卡死**（大 switch 触发）→ **回滚到原始 if-else 链**（fall-through 记已知限制，下次用标签跳转方案）
- **%X/%llX 大写**：emit_hex_digits/emit_ll_hex_digits 加 upper 参数（0x57→'a' / 0x37→'A'）+ lxU/lxU32 标签（%X/%llX 分派）
- 行为测试扩到 20 用例（位域/浮点格式/hex/多维数组/字符串比较/指针运算/switch）——**19/20**（仅 %08x 零填充/%#x 前缀 已知限制）
- 诊断沉淀：v1 编译卡死 = jy 镜像 C/jy 不一致 → 逐个回滚 jy 3 项仍卡 → 回滚 C 端 switch 才恢复（定位到 C 端标志变量方案）
- C/jy 双版；三代自举 + 133/133 + H1==H2 133/133；种子 qcc_EE0755A8_seed.exe

## 9931ab80 (2026-08-06)
**行为正确性测试体系 + printf %- 左对齐 + LL 数组 nll 传播：新不动点 9931ab80**

- **行为测试体系**（任务单最重要项）：新增 tests/behavior/（10 用例 + run_behavior.py），编译+运行+断言 stdout==expected，防"编译过但全错"；覆盖 LL 打印/数组/cast/unsigned/数学/指针/结构/全局/fib/printf
  - 立即暴露 3 个真 bug：LL 数组链式加法 32 位、%-5d 左对齐缺失、printf 宽度路径崩溃
- **printf %-5d 左对齐**：'-' flag 解析 + sc+252 标志槽 + %d 双路径（右对齐先空格后数字 / 左对齐先数字后空格）
  - **最大坑：r10 是 printf 内建的 handle**，%d padding 用 r10 当临时寄存器 → 破坏 handle → WriteFile 空输出（症状 w5 空输出，调试 3 轮才定位）
  - 修复：pad 先存 edx，left flag 检查用 eax（不碰 r10）
- **LL 数组 nll 传播**：case 14 数组读取 esz==8 设 nll[n]=1（LL 数组元素链式 a[0]+a[1]+a[2] 此前走 32 位加法得 0）
- 行为测试 13/13（C 端 + v1 端）；ll_rest 15/16 + 任务单 16/16
- C/jy 双版；三代自举 + 133/133 + H1==H2 133/133；种子 qcc_9931AB80_seed.exe

## fbe6ceae (2026-08-06)
**unsigned 变量 nuns 传播（(long long)u 零扩展）：任务单复测 16/16 全绿**

- 修复 (long long)u（u 为 unsigned int）错误符号扩展：上一轮 cast movsxd 的 `!nuns[n]` 判断因 unsigned 变量 nuns 未传播而误触发 → -1
- 修复：变量节点传播 `var_is_uns → nuns[n]=1`（C/jy 双版），movsxd 判断恢复正确
- 任务单复测：unsigned >=/<=/>/</==/!= 全路径、除法/取模/逻辑右移、pow(2.0,10) int 实参、fib(10)=55 行为断言 → **16/16**
- C/jy 双版；三代自举 + 133/133 + H1==H2 133/133；种子 qcc_FBE6CEAE_seed.exe

## 3a94b788 (2026-08-06)
**%llx 64 位十六进制 + (long long)int 符号扩展 + LL 数组 8 字节元素：新不动点 3a94b788**

- %llx/%llX：新增 emit_ll_hex_digits()（64 位无符号十六进制 div rcx）+ %x 处理器 ll_cnt>=2 跃迁（lx32 回退），镜像 %lld/%llu 模式
- (long long)int 符号扩展：int 变量加载后若 nll 且非 unsigned 加 movsxd（48 63 C0）；asm_zh.c/jy 新增 符号扩展 助记符；局部+静态双路径
  - **jy 坑**：`否 mov_eax_rip(...); 若 (...) {...}` 没花括号 → 甲言 若 落在 否 外**无条件执行** → LL 全局被 movsxd 覆盖（-1294967296 错误）；修复加 `否 { }` 花括号
- LL 数组：数组 esz 只认 fnptr/指针/char/double→8，其他一律 4 → `long long a[3]` 元素 4 字节重叠错位；修 is_ll→8 + 局部/静态数组设 is_ll 标志（读写 64 位自动生效）
- ll_rest 探针 16 例 15/16（仅剩 struct sizeof 对齐）；%lld/%llu 双端回归 8/8
- C/jy 双版；三代自举 + 133/133 + H1==H2 133/133；种子 qcc_3A94B788_seed.exe

## 01134780 (2026-08-06)
**%llu unsigned long long 打印 + ULL 变量声明修复：新不动点 01134780**

- 新增 emit_ll_unsigned_digits()：无符号 64 位十进制（无符号检查，div rcx 无符号）；%u 处理器加 ll_cnt>=2 跃迁（lu32 回退），镜像 %lld 模式
- 修复 unsigned long long 变量声明：is_ll 检测只认 "long"+"long" 相邻，`unsigned long long` 的 tk 停在 "unsigned" → 检测失败 → 变量被当 32 位 int
  - 症状：`unsigned long long x = 12345678901234567890ULL; printf("%llu", x)` 打印 4204667（=fmt 字符串地址！movabs 值被 mov eax,addr 覆盖，x 槽从未被写）
  - 三处修复：is_ll 检测加 unsigned 前缀组合 + 第三个关键字 long 消费（局部声明与参数解析各一处）+ ULL 变量 is_uns 置位
- %llu 8 例（小/大/最大 2^64-1/2^63/变量/混合/u32/减法）C 端与自举端全 PASS；%lld 回归 8/8
- C/jy 双版；三代自举 + 133/133 + H1==H2 133/133；种子 qcc_01134780_seed.exe

## afb6e8a5 (2026-08-06)
**%lld / long long 打印完整修复：64 位取参 + 64 位十进制发射器 + 负值参数 64 位压栈**

- emit_fmt_loop 新增 LL 计数槽 sc+244：'l' 前缀递增、每 spec 清零（mov_mbrp_reg 第二参是寄存器号，必须先 mov_r_imm(0,0) 清零 eax）；%d 分派 sc+244>=2 → 64 位路径
- 新增 emit_ll_digits()：test rbx,rbx 符号检查 → 负号 + neg rbx → 64 位无符号 div rcx → 反向写临时区 [rbp-56] 再前向拷出
- 参数压栈 nll[c] → push_r64(0)（根因：原 push_r 只压 32 位，负 LL 高 32 位丢 → 4294967254 类错值）
- 修复 emit_ll_digits neg rbx 的 REX.B：49 F7 DB = neg r11（fmt 指针被取反）→ div 商溢出 #DE 崩溃；正确 48 F7 DB（asm_zh 的 取反64 本就 r&8 正确，C 端硬编码 B=1 是复制粘贴 bug）
- resolve_patches Jcc 范围 3-9 → 3-11；patch_label 补 is_jmp=10(小跳 jl)/11(大跳 jg)
- asm_zh.c/jy 新增 测试64 助记符（test r64,r64 = 48 85，REX.B 必须 0）
- %lld 8 例（正/负/乘/大/零/最小/ld/d32）C 端与 v1 自举端全 PASS
- C/jy 双版；新不动点 **afb6e8a5**；三代自举 + 133/133 + H1==H2 133/133；种子 qcc_AFB6E8A5_seed.exe

## 90f4a3af (M8, 2026-08-06)
**审计 M8: #include 文件读取加 4MB 上限（编译不可信源码 = 任意大文件读取面）**

- 根因：pp_read_file（#include 展开的文件读取）无大小上限，任意路径任意大小文件直读。
- 修复：pp_read_file 加 4MB 上限，超限干净报错。jy 自宿主侧走 read_file（原有 1MB 上限）已覆盖。
- 说明：read_file（主输入 + qcc_rt.c 前置）原有 1MB 上限不变。
- 不动点不变（宿主运行时检查，非代码生成）。131/131 + H1==H2 128/128。

## 0d817a34 (M4, 2026-08-06)
**审计 M4: asm_zh.jy 补齐 9 个缺失助记符, 双版汇编器镜像对齐**

- jy 缺失 9 个: 存字节/存字节0r12/存指8/16/32/64/存浮/零扩展字/零扩展字节（审计说 6, 实比 9）
- 补齐后 asm_zh.jy 可编译为 asm_zh_jy.exe; 30 用例 C/jy 汇编输出逐字节一致
- 不动点不变; 131/131 + H1==H2 128/128

## 9e2233dc (2026-08-06)
**数组初始化器 >256 元素支持（块链替代块节点 256 子槽上限）**

- 根因：brace_arr_init 把赋值都挂到单个 case-5 块（256 子槽），>256 静默丢（先加报错）。
- 修复：赋值改为块链累积（arr_chain_add：每块 ≤200 赋值，满则链新子块；深度 n/200 防爆栈），
  顶层挂根块（arr_blk_root）。5200 元素数组现正确（原全 0）。
- 教训：链推进会改当前块指针，挂链必须挂首块（arr_blk_root）——初版挂尾块导致前 200 赋值全丢。
- 新增 big_array_test.c（500 元素；133 测试）。
- C/jy 双版；新不动点 **9e2233dc**：三代自举 + 133/133 + 数学 13/13 + H1==H2 128/128。

## c4a02739 (2026-08-06)
**数学函数调用 int 参数自动提升为 double（pow(2.0,10)）**

- 根因：arg 压栈按 ndbl 标志走，int 参数（10）压 4 字节 → 读 8 字节 garbage →
  pow(2.0, garbage)=1.0；atan2(1,1) 是巧合通过（两个相同垃圾 → π/4）。
- 修复：arg 压栈改 `ndbl[c] || fn_dbl_get || fn_math_iat(fname)>=0` —— 数学函数调用
  所有参数强制转 double（cg_f + push_xmm0）。
- `pow(2.0,10)`→1024.000000、`pow(8.0,-2)`→0.015625、`pow(2.0,n)` 全过。
- 注：fn_dbl_set（用户函数 double 参数签名）定义了但从未被调用——用户函数 double 参数
  提升依赖 arg 的 ndbl，非字面量 int 参数（double f(double) 传 int 变量）仍有缺口，待后续。
- C/jy 双版；新不动点 **c4a02739**：三代自举 + 132/132 + 数学 13/13 + H1==H2 128/128。

## 523799c7 (2026-08-06)
**相邻字符串字面量拼接（标准 C 特性）**

- 词法器在读完整段字面量后窥探下一个非空白字符；若为 `"` 则继续追加同一行（跨空格/换行）。
  `"a" "b"` → `"ab"`。
- C/jy 双版；宿主与自宿主均正确（"Hello " "World" → Hello World）。
- 4 用例全过（拼接/三段/跨行/转义）；132/132 + 数学 13/13 + H1==H2 128/128。
- 新不动点 **523799c7**。

## fa8e6540 (2026-08-06)
**字符串字面量上限 510→2046（str_tbl 扩到 2048 行宽）+ 静态槽上限 4M→8M**

- str_tbl[1024][512]→[1024][2048]，str_macros val[512]→[2048]，词法器/宏上限 510→2046。
  1000-2046 字符字面量全通，超限干净报错。
- 静态槽上限 4194304→8388608：自宿主编译 qcc_work.jy 时 stc_n≈4.1M 逼近旧上限
  （str_tbl 变大后超限静默 rc=1，gdb/调试打印实证）。
- 新增 longstr_test.c（600 字符单字面量；132 测试）。
- 已知：相邻字符串字面量拼接不支持（"A" "B" 只存第一个）——待后续。
- 新不动点 **fa8e6540**：三代自举 + 132/132 + 数学 13/13 + H1==H2 128/128。

## 7010a07f (2026-08-06)
**expr_is_unsigned 表达式传播（补 M1 最后一块：`(u-1) > 0` 判 unsigned）**

- 二元运算结果类型按 C 通常算术转换传播：比较/逻辑→int；移位→左操作数类型；
  加减乘除取模位运算→任一操作数 unsigned 则 unsigned。
- 数组元素 arr[i] → 元素类型（数组变量 unsigned 标志）。
- `(u-1) > 0`、`(u>>1) > 0`、`a[0] > 0` 等现为无符号比较（原按有符号错判）。
- C/jy 双版；新不动点 **7010a07f**：三代自举 + 131/131 + 数学 13/13 + H1==H2 128/128。

## 64847608 (2026-08-06)
**审计 M6: qcc_rt.c 可被 gcc 编译（原缺 #include + 签名冲突，仅自宿主链可用）**

- gcc 护栏：`#ifdef __GNUC__` 下 include stdio/stdlib/string.h + 声明 qcc 内建
  （_va_alloc/_setpos/_getpos/_exit_proc）；函数实现包 `#ifndef __GNUC__`（gcc 用 libc 版本）。
- 签名标准化：realloc(int→size_t)、strcpy/strcat(返回 char* + const)、strncmp(const+size_t)。
- `gcc -O2 -Wall -c srclib/qcc_rt.c` 现在零警告通过（原报错）。
- 自宿主不变：qcc 跳过标准头 + #ifndef 分支走自定义实现；三代自举收敛。
- 新不动点 **64847608**：三代自举 + 131/131 + 数学 13/13 + H1==H2 128/128。

## 17471a35 (2026-08-06)
**审计 M5: jyld .data SizeOfRawData 动态计算 + 数组初始化器上限守卫**

- M5: .data 节 SizeOfRawData 硬编码 0x4000(16KB) → 动态计算(msvcrt_end+out_len[OUT_DATA] 对齐 512)，
  初始化数据超限不再静默丢失。顺带规范化 jyld.c 三重 CRLF 历史编码损坏(2182 处)。
- 数组初始化器: 块节点仅 256 子槽，>256 元素静默丢 → 加 arr_init_leaf_n 计数器，
  >256 干净报错。ginit 128→4096 + 溢出报错。
- 验证: qcc -c + jyld 全管线 (hi M5 / 42 / 1 2 3 均过)；256 元素数组过、257 干净报错；
  131/131 + 数学 13/13 + H1==H2 128/128。
- 新不动点 **17471a35**。

## 0d817a34 (2026-08-06)
**审计 M7: pp_eval 括号感知（#if 复杂条件编译求值错误）**

- 根因：拆分 ||/&&/比较 不感知括号，(A||B)&&C 在括号内错拆；
  且外层括号剥离只看首尾字符，(1<2)&&(2<3) 被误剥成 1<2)&&(2<3 → 失衡错值。
- 修复：3 个拆分循环加括号深度跟踪（仅深度 0 拆）；外层剥离改为"首个 ( 的匹配 ) 必须
  在末尾才剥"。C/jy 双版。
- 新增 pp_eval 用例：`(A||B)&&C` / `(1<2)&&(2<3)` 等 4 例全过。
- 新不动点 **0d817a34**：三代自举 + 131/131 + 数学 13/13 + H1==H2 128/128。

## 90f4a3af (2026-08-06)
**审计 M9: 函数体表 512 上限守卫（fvb/fve/fr_start/fr_end 越界写）**

- 根因：fvb/fve[512] 按 fvn 写入，无上限检查；>512 个函数定义 → 越界写。
- 修复：函数体收尾处 `fvn >= 512` 守卫，干净报错退出。C/jy 双版。
- func_tbl[512] 原本已有 `>=512` 守卫（返回 -1），无需再改。
- 新不动点 **90f4a3af**：三代自举 + 131/131 + 数学 13/13 + H1==H2 128/128。

## 28764852 (2026-08-06)
**审计 M2: struct 字段 32 上限守卫（原溢出写进 stypes[si+1]，多结构互相踩崩溃）**

- 根因：字段表 foffs/fnames/... 各 32 项，无边界检查。单结构 40 字段"碰巧"正常
  （溢出落进未用的 stypes[1]），但**两个 40 字段结构互相踩 → 0xC0000005 崩溃**（实证）。
- 修复：st_field_sz_r / st_field_bit / st_union_field 三处加 `fn >= 32` 守卫，
  干净报错退出（不再静默内存踩踏）。C/jy 双版，宿主与自宿主均拦截（实测 rc=1）。
- 教训：jy 镜像脚本若中途断言失败，**之前的修改不会写入**（write 在结尾）→ 少改一处
  守卫导致自宿主不拦截。每处守卫单独脚本验证更稳。
- 新不动点 **28764852**：三代自举 + 131/131 + 数学 13/13 + H1==H2 128/128。

## 2cbc0d00 (2026-08-06)
**审计 M3: double 字面量表 512 守卫 vs 1024 容量 → 第 513+ 个静默变 0.0**

- 根因：dbl_hi/lo[1024] 容量，但词法器写守卫是 `dbl_n < 512`（hexfp/小数/负号三处），
  且编译器自身先消耗 ~2-3 个条目 → 用户第 ~510 个字面量起静默 0.0（gdb/字节扫描实证 d508 已坏）。
- 修复：守卫 512→1024 + 表满时 fprintf+exit(1) 干净报错（不再静默 0.0）。C/jy 双版。
- 教训：jy 镜像脚本在 `^=` 处截断导致原守卫闭括号 `}` 残留 → 花括号失衡 → 自宿主 v1 崩溃
  （`v1 --test` 0xC0000005）。修复多余 `}` 后自宿主恢复。
- 新增 dbl_literals_test.c（131 测试）；新不动点 **2cbc0d00**：三代自举 + 131/131 + 数学 13/13 + H1==H2 128/128。

## 9cdc57a0 (2026-08-06)
**浮点调用对齐修复：数学函数调用结果直接作 printf 参数不再崩溃（审计 P1 剩余面）**

- 根因：pad8 启发式公式 `((nargs+extra+5)&1)` 只在语句级正确；表达式嵌套时（printf 参数里的 pow，
  fmt 已压栈偏移 8）算错 → rsp 未 16 对齐 → msvcrt pow 的 movdqa SIGSEGV（gdb 实证 edx/rsp=8 mod 16）。
- 修复：数学 IAT 调用改显式对齐 —— r15 保存 rsp → `and rsp,-16` → sub 32 shadow → call → 恢复。
  确定性对齐，不再依赖启发式。
- 数学函数全为 1-2 double 参数（extra=0），此路径覆盖全部。
- `printf("%f", pow(2.0,3.0))` 现输出 8.000000（原空输出/崩溃）。
- 新增 math_call_test.c（130 测试）；新不动点 **9cdc57a0**：三代自举 + 130/130 + 数学 13/13 + H1==H2 128/128。

## 52c8b416 (2026-08-06)
**审计 M1: unsigned 比较/除法/取模语义 + 有符号除法 CDQ 修复（内核命门）**

- unsigned 比较：cgc/64位比较用 setcc_u（setb/seta/setbe/setae），`0xFFFFFFFFu > 0` 现为真
- unsigned 除法/取模：xor edx,edx + div（32/64 位），`0xFFFFFFFFu/2 == 2147483647`
- **顺带修复既有 P1 bug**：32 位有符号除法用 48 99 (cqo) 检查 RAX 位63，32 位负数高 32 位为 0 → RDX=0 → 变无符号除法，`-7/2` 误算 2147483644！改为 99 (cdq) 检查 EAX 位31 → `-7/2 == -3`
- 新助记符：无符号除64/无符号除余64（asm_zh C/jy 双版）
- 64 位比较旧文本-字节不配对（置低=0x92 却发 0x9C setl）一并修正
- 新不动点 **52c8b416**：三代自举 + 129 测试（新增 unsigned_test.c）+ 数学 13/13 + H1==H2 128/128 全绿

## 8fea2afe (2026-08-06)
**printf scratch 重构：缓冲下移 4096B + %s 边界参数化 + 字符串字面量防挂死（审计 P1/#4）**

- 缓冲从 [rbp-272] 下移到 [rbp-4368..rbp-273]（4096B，16 对齐），状态槽/&written 留在 [rbp-272..] —— 修复 240B 处被 WriteFile 计数覆盖的既有缺陷（300+ 字符输出正确）。
- %s 边界检查参数化：emit_fmt_loop(bound_disp)，printf/putstr 传 -272（lea r9,[rbp-272] + cmp r12,r9; jae），sprintf/snprintf 传 0 不设界（用户缓冲标准语义）。
- 500A 长串现完整输出 511B（原截断 277B）；100-500 字符字面量全通。
- 字符串字面量 >510 字符：干净报错退出（原截断后词法器死循环挂死）。
- 新不动点 **8fea2afe**：三代自举 + 128 测试 + 数学 13/13 + H1==H2 128/128 全绿。

## e6c32556 (2026-08-06)
**审计 H2 修复：printf %s 缓冲越界防护 + %s/%d 验证**

- %s 复制循环顶部新增缓冲上限检查：cmp r12, rbp / setae / movzx / test / jnz，r12 达 rbp（272B scratch 起点 [rbp-272]）即停止，防止覆盖保存的 rbp/返回地址（审计 P1 安全漏洞）。
- 助记符对齐：置高等=setae(0x93)（非 置高=seta），movzx 不带 0x40 REX，patch_label is_jmp=3=非零跳 —— 保证 H1==H2 逐字节一致。
- C 版与甲言版同步镜像（qcc_x86.c L4521 / qcc_work.jy L4262）。
- 验证：三代自举收敛 + 128 测试全过 + printf %s/%d/%s截断(272B)/%% 4 用例全过 + 数学套件 13/13 + H1==H2 127/128（printf_precision 为既有 asm_zh 浮点解析 1-ULP 差异，与本改动无关）。

## 05615262 (2026-08-06)

**fp_parse 小数精度修复**

- 小数部分改为"整数累加 + 单次除法"（fr = fr*10 + digit; sc *= 10; v += fr/sc）
- 消除 fr*=0.1 累加误差 → 0.015625 等小数值精确
- pow(8.0,-2.0)=0.015625、pow(4.0,-0.5)=0.5、exp(-1.0) 全通过
- C 版 + 甲言版双镜像

## dc0d5dfb (2026-08-06)

**负 double 字面量 ndbl 修复**

- `-x.x`（负号 + double 字面量）parse 时未设 ndbl 标志 → 参数按 int 压栈（push rax 而非 push_xmm0）
- fabs(-2.0)/fabs(-2.5)/floor(-3.7)/atan2(-1,-1) 全修复
- 遗留：fp_parse 对 0.015625 等小数的解析精度（累加误差，pow(8.0,-2.0) 比较失败）

## 7287147d (2026-08-06)

**修复浮点多参调用（审计 BUG-1）+ 导入表重构**

- 外部数学函数（pow/atan2/fmod/sqrt/cos/...）经 msvcrt IAT 调用（Win64 ABI：double→xmm + rsp 16 对齐）
- 非 coff 模式导入表扩展：kernel32 + msvcrt 双 DLL，IAT/ILT 每 DLL 独立 + 0 终止
- DATA_RVA_OFF 0x140 → 0x300（导入区让位）
- H1 修复：code 缓冲比较 IMAGE_BASE → CODE_BUF_CAP
- 已知遗留：fabs(-5.5) 负字面量常量池、pow(2.0,10) int→double 转换

## 16217ef2 (2026-08-06)

**预处理器 #include 支持**

- `#include "file"`：引号包含本地文件（lex 前条件编译感知展开）
- `#include <file>`：尖括号系统头跳过（自包含模式）
- 嵌套 include（最多 8 层）、条件分支中正确跳过
- 文件不存在 → 硬错误
- C 版 + 甲言版双镜像

## e6e63fad (2026-08-05)

**预处理器 #undef + #error**

- `#undef NAME`：从数字/字符串/函数三个宏表删除宏
- `#error msg`：硬诊断（stderr 输出 + exit 1）
- 条件编译假分支中正确跳过 #undef/#error
- C 版 + 甲言版双镜像

## 918e6a5f (2026-08-05)

**asm_zh 升级通用汇编器 + LL 汇编路径对齐**

- asm_zh.c / asm_zh.jy：新增 12 个 LL 64 位助记符（移动64/除64/除余64/左移64/算术右移64/逻辑右移64/与64/或64/异或64/置低等于/置高等于/存静字节），加64 通用化
- qcc：LL 比较双 REX 修复、mov64 -S 文本带高 32 位
- LL 场景 H1==H2 逐字节一致

## a5328650 (2026-08-05)

**long long 大字面量全链路**

- lexer 64 位字面量累加（v64 + tv/tll_hi 高低 32 拆分）
- 全局/静态 LL 变量 64 位读写（case 1/7/10 + g_is_ll 注册）
- case 2 LL 分支补全：MD 取模、64 位移位、64 位位运算
- case 0 字面量组合改无符号拼接
- cast 优先级（prim 不吞运算符）
- long long 函数参数 64 位传递
- nll_hi 动态分配（静态 1MB 数组超 .data 段限）

## 8fb282e0 (2026-08-05)

**hexfp 十六进制浮点 + 函数式宏多行/嵌套 + qcc_rt.c cwd 无关**

## f93ebdb0 (2026-08-05)

**修复 11 个 C 语法缺口**

- 位域 / 嵌套 struct 定义挂死 / sizeof 类型表 / 指针自增自减差值
- unsigned 语义 + %u + 逻辑右移 / register / 多维数组初始化(2D)
- 结构体指定初始化器 / 柔性数组 / 八进制字面量 / 函数式宏

## 8fa4bae1 (2026-08-05)

**条件编译 + 两遍生成迭代修复**

- #ifdef/#ifndef/#if/#elif/#else/#endif + pp_eval 表达式求值
- 修复 pass-2 代码增长导致 .text/.data 重叠（ERROR_BAD_EXE_FORMAT 193）
- gen_final 门控 -S asm 单次发射

## 更早不动点（历史）

| SHA 前缀 | 内容 |
|:--|:--|
| b85023e4 | 汇编器完善：无符号除 + 未知指令报错，H1==H2 全量对齐 |
| ec7707d6 | fnptr 数组修复 |
| 5770aaee | float 支持 + 多文件验证 |
| 41aa111a | 刀锋容量 |
| 1ec72e71 | 字符串/2D/3D 数组 |
| 2ddc550f | 甲言 5 大缺陷修复 |

---

## 版本规范

- 每次发布：`scripts/build.ps1` 跑通（自举三代 + 128 测试）
- 新不动点 = 三代一致的新 SHA，登记到 README.md 与本文档

## 2aad40b6 (2026-08-18) — git 冒烟攻坚 5 bug (17-21) + prelude 三连修 (18/22)

**git init 冒烟深入 (pathname_array → commondir → xmalloc → lockfile)**

- **#17 函数内 static struct 数组误走栈帧**: blk() 无 body 局部 struct 分支无视 is_static → path.c pathname_array[4] .data 槽 0 → gitdir 乱码。修: 数组→var_static_arr/var_static_struct, ={...} 进 ginit; 附修未定长 [] 推断 (fsck.c bufs[]) + 非 static 数组 brace init
- **#18 prelude size_t 宏冲突**: `#define size_t unsigned int` 与 typedef 8B 冲突 → strbuf 布局 16B 从未真正修复。删宏; 附 qcc_vsnprintf 缺原型 (补声明)
- **#19 字符串字面量拼接 (qcc lexer)**: `"..."PRIuMAX"..."` 宏展开后 4 段独立 STR 不连接 → wrapper.c die 消息空数字。修: STR 发射点检查前一 token 拼接
- **#20 typedef 8B (size_t) 变量/参数 is_ll+is_uns 缺失**: static size_t limit=SIZE_MAX 存 32 位 + setg 有符号比较 → xmalloc 误报 OOM。修: tdefs 加 is_uns, 变量/全局/参数三处传播
- **#21 ++/-- 目标字段误解引用**: `sb->buf[sb->len++]` 的 size_t 字段被当指针字段解引用。修: cg_incdec_target 标记
- **#22 vsnprintf 截断语义 (prelude)**: 旧 msvcrt _vsnprintf 截断返回 -1 (非 C99) → strbuf_vaddf maxsize 略小 die "unable to format message"。修: 截断时增长缓冲测长
- 验证: v1..v5 = 2aad40b6, 回归 256/256, 473/473 git .o 零失败, --version exit=0
- 冒烟: init 过 commondir/xmalloc, 崩于 lockfile commit (commit_lock_file_to lk=0, repository.o 函数编译错疑) — 下一轮
