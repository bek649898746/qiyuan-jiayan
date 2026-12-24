#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""check_opt_gate6 —— 路线 v3 Gate 6「-O1 保守中端 pass 窗口」判据（2026-12-20 虾米）。

对象：`srclib/opt_zh.jy` 新增三 pass（共享语义路径，不碰 IR 元数据结构）：
  · 常量装填折叠（长整立即数比较/运算窗口，类19）：`--no-im`
  · 冗余符号扩展消除（块内非负常量恒等，类20）：`--no-sx`
  · 常量直用（算术/比较第二操作数→立即数，类21）：`--no-cu`
  · 折后死装填删除（被折用的常量来源若死且无它用→删，类22）：`--no-dd`
  · 死压弹对消除（平衡 push/pop 中间无栈/控流且弹后 rX 死→两端删，类23）：`--no-dpp`
  · 同块重复取帧消冗（直线块内同宽同址取帧→删/换移；存帧同址/重叠失效，类24）：`--no-rl`
  · 重复 64 位复制消除（同值副本再移/自移→删；源或目的被写失效，含 LSP 行动作替换，类25）：`--no-dc`
  · 窥环提（peep 链按 CFG 回边找叶环，槽提升走 环提核；full 链补 LSP 未覆盖环）＋ 存栈64[rsp+0] 保帧槽表（随类24）：`--no-lp` / `--no-rl`
  · 尾调用优化（函数内 调用+加栈+跳转 epilogue；epilogue 与 prologue 严格对称 + callee 函数入口别名 + 无栈参数/取参/对齐栈 ⟹ 多行替换为 加栈/弹栈/跳转 callee，类27）：`--no-tc`
  · 常数乘/左移强度削减（`移动 r0,2^p`+`乘 rD,r0`→`左移 rD,p`；`移动 r0,K`+`移32 r1,r0`+`左移 rD,cl`→`左移 rD,K`，类28）：`--no-sr`
  · Gate 6.8 精化：TCO 多行替换 `加栈 M`+`加栈 F` 合并为 `加栈 M+F`；窥环提 只读槽（存数=0）不做出口回写；
    `移动/移即 r0, K(非负)` 紧邻 `符号扩展(64) r0, r0` ⟹ 符号扩展恒等删（类20，主循环判定，不扰 长折窗 g6净）。
  · Gate 6.9 寄存器复制折叠（虚拟指令流上：A `移64 rD,rS`+`<比较> rD,X`、B `移64 rD,rS`+`<算术> rD,X`+`移64 rS,rD`，rD 死/X 不含 rD，类29）：`--no-cf`
  · Gate 6.13 压弹累折（`移64 rD,rS` + 压栈 rD + 直线 BODY + 弹栈 rD + `<算术> rD,X` + `移64 rS,rD`，rD 死/X 不含 rD ⟹ 删四端、算术改写为 rS；类30）：`--no-pa`
  · Gate 6.14 长移折（`移64 rD,rS` + `<算术> rD,X` + `移64 rT,rD`，rD 死/X 不含 rD,rT ⟹ A 目标 rT、B 改 rT、删 C；类31）：`--no-lf`
  · Gate 6.15 循环旋转（头测试守卫 + 底部复制有效测试 + 取反跳新标号；`.删/.替/.增` 记账；类32）：`--no-ro`
  · Gate 6.16 环对齐（小环热顶 `.对齐 32` 伪指令；asm_zh 0x90 填充 + 同步少缩；类33）：`--no-la`
  · Gate 6.17 逆跳折（`jcc .Lx / 跳转 .Ly / .Lx:` ⟹ `!jcc .Ly` + 删 跳转；类34）：`--no-bj`
  · Gate 6.18 if-elimination 布尔物化（`测试/比较` + `jcc .Lelse / 移动 r0,A / 跳转 .Lend / .Lelse: / 移动 r0,B / .Lend:`（{A,B}={0,1} 互异）⟹ `置<cc'> al` + `零扩展 eax, al`；类35）：`--no-ie`
  · Gate 6.19 置测折（`置cc al / 零扩展 eax, al / 测试 r0, r0 / jcc L` ⟹ 删 测试 + jcc 直接按原标志改写；合并布尔物化形态整体直折；类36）：`--no-bf`
  · Gate 6.20 布尔条件跳化约（物化 r0∈{0,1} 后任意 jcc 按集合语义化约：恒真→跳转、恒假→删、其余→原 cc/!cc；类37）：`--no-jc`
  · Gate 6.21 存取同址折（`存帧/存栈 [addr], rD` 紧跟 `取帧/取栈 rD, [addr]` 同宽同址同寄 ⟹ 删冗余取；类38）：`--no-sl`
    · Gate 6.22 扩展：原始行非相邻、但上一条已发射有效指令为匹配存（中间仅被删指令/记账行，无标号）⟹ 删冗余取（同 `--no-sl`/类38）
    · Gate 6.23 扩展：`压栈 rD` 后紧接 `取栈64 rD, [rsp+0]`（同寄回读）⟹ 删冗余取（同 `--no-sl`/类38）
  · Gate 6.24 装填后继融合（`移动 rX,K`（K 0..127）紧接 `移32/移64 rD,rX` / `<op> rD,rX` / `压栈 rX`，
    rX 之后死（ef寄死 纯文本判据）⟹ `移动 rD,K` / `<op'> rD,K`（比较→比较32）/ `压栈 K`；类39）：`--no-ef`
    · 三层扩展（同 --no-ef）：`移动 rX,K / 符号扩展(64)? rX,rX / 消费者`（K 非负 ⟹ 符扩恒等）三行融成一行（返 3）。
    · Gate 6.26 扩展（同 --no-ef）：D 形态 `移动 rX,K / 存帧32 [rbp+d], rX`（rX 之后死，ef寄死 跨 .L 标号先写覆盖）
      ⟹ `存帧立32 [rbp+d], K`（补 ⑰ 存后死 遇标号拒的缺口）。
    · Gate 6.27 扩展（同 --no-ef）：D2 形态 `移动 r0,K / 存静32|存静64 [rip+d], eax|rax`（r0 之后死）
      ⟹ `存静立32|存静立64 [rip+d], K`（asm_zh 新增两条 RIP-相对立即数存指令 C7 05 / 48 C7 05）。
    · Gate 6.28 扩展（同 --no-ef）：E 形态 `移动 r0,K / 写字符 [r12], al`（r0 之后死，ef寄死 跨 自增/自减）
      ⟹ `写字符立 K`（asm_zh 新指令 41 C6 04 24 ib = mov byte [r12], imm8）。
    · Gate 6.29 扩展（ef寄死 共享增强）：ef寄死深(从行,r,深) 跨 无条件/条件跳转（目标唯一定义；深限 2 层防环）——
      `跳转 L` ⟹ 仅目标处死；jcc L ⟹ fallthrough 与 目标两侧都死；解锁 比较链/开关 等 56 处装填融合。
    · Gate 6.30 扩展（同 --no-ef）：D3 形态 `移动 rX,K / 存帧64 [rbp+d], rX`（rX 之后死）⟹ `存帧立64 [rbp+d], K`
      （asm_zh 新指令 48 C7 /0 disp imm32 符号扩展）。
  · Gate 6.25 窥栈对消融 / 符扩移合并（类40，`--no-pp`）：`弹栈 rX / 压栈 rX`（rX 之后死）⟹ 删两行；
    `符号扩展(64)? rX,rX / 移64 rD,rX`（rD≠rX，rX 之后死）⟹ `符号扩展 rD,rX`（ef寄死 判据）。
判据：
  1. 三个互不重叠的最小触发输入：全开时仅目标类命中（另两类 = 0）；
  2. 各自 `--no-<pass>`：目标类归零，且输出回退与「三 pass 全关」基线逐字节一致；
  3. 全开输出可被 `asm_zh.exe` 汇编（rc=0）；
  4. 负控：全开目标类 > 0（不是永绿）；且负例（负立即数 / 缺 pop / rT 活）行为符合保守预期；
  5. 真实产物：bench/loopsum.c 的 `-S --no-meta` 文本经新优化器，三 pass 均命中（`[中端]` 计数 > 0），
     全开输出可汇编；运行产物输出 `LOOPSUM 700000000`、rc=0；
     另用 C 探针（长整比较/位运算/负常量）端到端对拍默认直编与 peep 链输出一致；
  6. `--no-im --no-sx --no-cu` 时新计数全 0（开关关时行为不变）；
  7. Gate 6.5：窥环提 专项正/负例（调用/取址泄漏/三寄存器占用拒）、loopsum 窥环提命中、`--no-lp` 单关；
  8. Gate 6.6：尾调 专项正例（tc=1，多行替换 + 汇编 + `--no-tc` 单关）+ 负例（epilogue 不对称 / callee 非函数入口 / callee 栈参数拒）；
  9. Gate 6.7：移乘折 专项正例①（乘 2^p → 左移 p）/②（左移 cl → 左移 imm）+ `--no-sr` 单关 + 负例（非 2 幂 / r0 活 / 移位量 >255）；
 10. Gate 6.9：复移折 A/B 正例 + `--no-cf` 单关 + 负例（rD 活 / X 含 rD / 中段普通指令 / 移32 宽不符）；loopsum cf > 0；
 11. Gate 6.10：长比折 前置 行动作==2（宽64 移 r0<-rS）感知 —— rA==0 且 死0 时 直接 比较 rS,K（loopsum 循环 13→12 条）；
 12. Gate 6.11：复移折 C（移64 rD,rS + 移64 rS,rD → 删回移）/ E（移64 rD,rS + 算术 rD,X，rD 与 rS 皆死 → 删移改 op rS,X）；
 13. Gate 6.12：peep 链 启用 存→取 跨块转发（跨块转；loopsum peep 输出含 `[跨块] 存→取 转发` 行；ALLNO 加 --no-cross）；
 14. Gate 6.13：压弹累折（类30，`--no-pa`）：虚拟指令流上 `移64 rD,rS` + 压栈 rD + 直线 BODY（无 rS/rsp/控流；对 rD 先写后读）+ 弹栈 rD + `<算术> rD,X` + `移64 rS,rD`（rD 死/X 不含 rD）⟹ 删四端、`<算术>` 改写为 `<算术> rS,X`；
     兼收 减栈8+存栈64 与 取栈64+加栈8 形态；loopsum 循环 12→8 条；ALLNO 加 --no-pa；
 15. Gate 6.14：长移折（类31，`--no-lf`）：`移64 rD,rS` + `<算术> rD,X`（类4 长算折窗 / 类0 单行；X 不含 rD/rT）+ `移64 rT,rD`（rT != rD/rS；rD 死）⟹ A 改目标 rT、B 改写 `<算术> rT,X`、删 C；
     loopsum 循环 8→7 条；ALLNO 加 --no-lf；
 16. Gate 6.15：循环旋转（类32，`--no-ro`）：`.Lh:` 头测试（测试块 [t..b]，末条条件跳 `.Lexit`）+ 体 + `跳转 .Lh`(l) +
     `.Lexit:`(l+1) ⟹ 头测试保留作首次守卫，分支后插新标号 `.Lrot:`，latch 处复制头测试有效指令 + 取反条件跳 `.Lrot`（`.删/.替/.增` 记账）；
     loopsum 循环旋转 > 0（含主循环；每轮省 1 条 `跳转`）；头测试有效指令禁含 rip 相对寻址（位置相关，不可复制）；ALLNO 加 --no-ro；
 17. Gate 6.16：环对齐（类33，`--no-la`）：热顶插 `.对齐`（asm_zh 以 0x90 填到 cp%粒度==0 并同步少缩 pdn 字节 ⟹ 布局/rip 记账一致）；
     Gate 6.31（16→32：loopsum 主环 49.8→99.6ms）；Gate 6.63 双阈值（CALLS-SLOW）：环体原始行数 <=64 → `.对齐 32`；65..96 → `.对齐 64`；>96 → 不对齐；
     已旋转环在 `.Lrot:` 前对齐，未旋转环在 `.Lh:` 前对齐；非 @QCCSKIP 守卫/不跨函数/latch=跳转 .Lh；ALLNO 加 --no-la；
 18. Gate 6.17：逆跳折（类34，`--no-bj`）：`jcc .Lx / 跳转 .Ly / .Lx:` ⟹ `!jcc .Ly` + 删 跳转（标签保留）；
     三行无侧表、可逆条件跳（旋逆名）、`.Lx` 唯一定义；ALLNO 加 --no-bj；
 19. Gate 6.18：if-elimination 布尔物化（类35，`--no-ie`）：jcc 前最后有效指令为 比较/测试 + 六行 `jcc .Lelse / 移动 r0,A / 跳转 .Lend / .Lelse: / 移动 r0,B / .Lend:`（{A,B}={0,1} 互异）
     ⟹ `置<cc'> al` + `零扩展 eax, al`（A=0,B=1 用 cc；A=1,B=0 用 !cc）；侧表/旋转/对齐全净、标号唯一定义且 `.Lelse` 仅本 jcc 引用一次；loopsum 布尔物化 > 0；ALLNO 加 --no-ie；
 20. Gate 6.19：置测折（类36，`--no-bf`）：`置cc al / 零扩展 eax, al / 测试 r0, r0 / jcc L` ⟹ 删 测试 + jcc 按原标志改写（非零跳→cc；为零跳→!cc）；
     若后接布尔物化 6 行则在 `置cc al` 行整体直折（按 jcc2 极性改写 置cc，全折省 3 指令 / 共享 else 半折）；loopsum 置测折 > 0；ALLNO 加 --no-bf；
 21. Gate 6.20：布尔条件跳化约（类37，`--no-jc`）：`置X al / 零扩展 eax, al / 测试 r0, r0 / jcc L` 中 r0∈{0,1}：
     小跳/低于跳 恒假→删 测试+jcc；大于等跳/高于等跳 恒真→跳转 L；非零跳/大跳/高于跳→原 cc 条件跳；
     为零跳/小于等跳→!cc 条件跳（置反名；不可逆则保守跳过）；loopsum 条件化约 > 0；ALLNO 加 --no-jc；
 22. Gate 6.21：存取同址折（类38，`--no-sl`）：`存帧/存栈 [addr], rD` 紧跟 `取帧/取栈 rD, [addr]`（同宽、地址逐字同、同寄、块净）
     ⟹ 删冗余取（存不改寄/标志，读回同值）；loopsum 存取折 > 0；ALLNO 加 --no-sl。
     Gate 6.22/6.23 扩展（同 --no-sl）：跨被删指令的存→取 / 压栈→取栈64[rsp+0] 回读。
 23. Gate 6.24：装填后继融合（类39，`--no-ef`）：`移动 rX,K`（K 0..127）紧接
     `移32|移64 rD,rX` ⟹ `移动 rD,K`；`<op> rD,rX`（加/减/与/异或/加64/与64/比较/比较64）⟹ `<op'> rD,K`（比较→比较32）；
     `压栈 rX` ⟹ `压栈 K`；rD≠rX、非 rsp/rbp、rX 在 k+1 后死（ef寄死 纯文本保守判据）、k/k+1 块净；
     须先于 ⑯（否则 移动 被拆成压栈/弹栈）；三层扩展：中间夹 `符号扩展(64)? rX,rX`（K 非负恒等）三行融一行；
     Gate 6.26 D 形态：`移动 rX,K / 存帧32 [rbp+d], rX`（rX 之后死，ef寄死）⟹ `存帧立32 [rbp+d], K`；
     Gate 6.27 D2 形态：`移动 r0,K / 存静32|存静64 [rip+d], eax|rax`（r0 之后死）⟹ `存静立32|64 [rip+d], K`（asm_zh 新指令）；
     Gate 6.28 E 形态：`移动 r0,K / 写字符 [r12], al`（r0 之后死；ef寄死 跨 自增/自减）⟹ `写字符立 K`（asm_zh 新指令）；
     Gate 6.29 ef寄死 跨 无条件/条件跳转（目标唯一；jcc 两侧都死；深限 2）；
     Gate 6.30 D3 形态：`移动 rX,K / 存帧64 [rbp+d], rX`（rX 之后死）⟹ `存帧立64 [rbp+d], K`（asm_zh 新指令）；
     loopsum 装填融合 > 0；ALLNO 加 --no-ef。
23b. Gate 6.25：窥栈对消融 / 符扩移合并（类40，`--no-pp`）：`弹栈 rX / 压栈 rX` 且 rX 之后死（块净）⟹ 删两行；
     `符号扩展(64)? rX,rX / 移64 rD,rX`（rD≠rX，rX 之后死）⟹ `符号扩展 rD,rX`；loopsum 窥栈符扩 > 0；ALLNO 加 --no-pp。
23c. Gate 6.31：比较分支融合（⑪，`--no-11`）极性/置cc 扩展：jcc 除 `为零跳` 外亦收 `非零跳`（正逆表 `逆/逆名` 按极性归一，
     直接条件 = 置cc 原条件/补集）；`置高`/`置高等` 纳入正逆表（补集 `低于等跳`/`低于跳`，原条件 `高于跳`/`高于等跳`）；
     r0 活半折路径保留 置X/零扩展 物化结果，删 `测试 r0,r0` 与原 jcc，直接以 `比较32` 标志发 `逆 L`（与 6.19 同语义）。
     Gate 6.31 同时根治 环对齐（类33）：`.对齐 16` → `.对齐 32`（小环热顶不跨 32B 取指/DSB 线；避免代码尺寸变化后 2× 回归）。
23d. Gate 6.32：载符扩（类41，`--no-ls`）：32 位载入紧跟自身符号扩展 ⟹ 单条 `movsxd r64, r/m32`：
     `取帧32 rD, [rbp+d]` / `符号扩展 rD, rD`（rD 非 rsp/rbp）⟹ `取帧符32 rD, [rbp+d]`；
     `取静32 eax, [rip+d]` / `符号扩展 r0, r0` ⟹ `取静符32 [rip+d]`（RIP 首行融合按 删首行→替新→删次行 记账保 disp 基准）；
     相邻、块净；loopsum 载符扩 > 0；ALLNO 加 --no-ls。
23e. Gate 6.33：移符折（类42，`--no-mf`）：`移32 rD, rS` … `符号扩展 rD, rD`（可夹 1 条不引用 rD / 非控流的直线指令，
     中间行原样保留；rD/rS 非 rsp/rbp；块净）⟹ 首行改 `符号扩展 rD, rS` + 删末行（低 32 位同值 ⟹ 符号扩展结果相同）；
     loopsum 移符折 > 0；ALLNO 加 --no-mf。
     Gate 6.34 扩展（同 --no-mf）：中间行可带 LSP 行动作（行动作!=0；行动作==2 时要求 行动寄一/二 != rD 或 中删!=0），
     首行改写后末行用 待删符行 延后删除，让中间行动作链照常经过输出钩子；loopsum 移符折 >= 100（132）。
23f. Gate 6.35：载移折（类43，`--no-fm`）：`取帧32|64 rS, [rbp+d]` 紧跟 `移32|64 rD, rS`（同宽；rS 之后死 ef寄死，或 rD==rS；
     rD 非 rsp/rbp；两行符线净/行动作净）⟹ 删两行发 `取帧32|64 rD, [rbp+d]`；loopsum 载移折 > 0；ALLNO 加 --no-fm。
23g. Gate 6.36：载符扩跨行扩展（类41 同 `--no-ls`）：`取帧32 rD,[rbp+d]` … `符号扩展 rD,rD`（可夹 1 条 `跨中可` 直线/行动作行；
     行动作==2 要求 行动寄一/二 != rD 或 中删!=0）⟹ 首行改 `取帧符32 rD,[rbp+d]`，末行用 待删符行 延后删除；
     载移折 产出的 `取帧32 rD` 亦合并后继 `符号扩展 rD,rD`（同一 lookahead）；loopsum 载符扩 >= 140（147）。
23h. Gate 6.37：移符折虚拟替换体感知（类42 同 `--no-mf`）：虚拟行 `移32 rD, rS`（行动作==2 宽32 的 移32 rD,rS，或 中文[k] 单行文本 `移32 rD, rS`，如 重复取帧消冗）
     后接（相邻或跨 1 条允许行）`符号扩展(64)? rD, rD` ⟹ `.删 原行 / .替 符号扩展 rD, rS` + 末行 待删符行 延后删除；
     rD/rS 非 rsp/rbp、mj 符线净+行动作净（跨行中间行不含 rD 或行动作允许）；MFA（行动作==2）/ MFB（中文 文本）正例
     + `--no-mf` 隔离 + 虚拟跨行负例；loopsum 移符折 >= 100。
23i. Gate 6.38：符扩移合并 3 行融合（类40/类42，`--no-pp` 同关）：`移32 rD,rS / 符号扩展(64)? rD,rD / 移64 rE,rD`
     （rE≠rD、rE/rD/rS 非 rsp/rbp；mj+1 符线净+行动作净；rD 从 mj+2 起死 ef寄死）⟹ `符号扩展 rE, rS`
     （待删符行 / 待删符行2 延后删两行）；6.33/6.34 文本移符折 与 6.37 虚拟移符折 两入口同一 lookahead（符扩后移并）；
     PP3A（文本）/ PP3C（虚拟）正例 + `--no-pp` 隔离 + 负例（rD 未死 / rE=rsp 拒）；loopsum 窥栈符扩 >= 6（6.37 前 3）。
23j. Gate 6.39：载移折 取帧符32 变体（类43 同 `--no-fm`）：`取帧符32 rS, [rbp+d]` 紧跟 `移64 rD, rS`（rD 非 rsp/rbp；
     rD==rS 或 rS 死 ef寄死；两行符线净/行动作净）⟹ 删两行发 `取帧符32 rD, [rbp+d]`；
     6.32/6.36 载符扩 两出口 lookahead：`取帧32 rD + 符号扩展 rD,rD` 后接 `移64 rE, rD`（rE≠rD、rE 非 rsp/rbp、rD 死）
     ⟹ 直接发 `取帧符32 rE`（待删符行 / 待删符行2 延后删 符号扩展 / 移64 行；类41+类43 同计）；
     loopsum 载移折 >= 190（192）。
23k. Gate 6.40：载符扩 旋头/旋尾 容忍（类41 同 `--no-ls`）：新增 块净旋 / 符线净旋（与 块净/符线净 同，但忽略
     旋头表/旋尾表 记账）；6.32 相邻载符扩 与 6.36 跨行载符扩 改用之（旋收尾 捕获折叠后有效指令）；
     loopsum 载符扩 >= 148（148）；LSRO（旋转环头 取帧32+符号扩展）正例 + `--no-ls` 隔离。
23l. Gate 6.41：间接调折（类44，`--no-ic`）：`移64 r10, rS` 紧跟 `调 r10`（rS 纯寄非 rsp/rbp；两行符线净/行动作净）
     ⟹ `.删 移64 / .替 调64 rS / .删 调 r10`（x86 call rS（FF /2 mod=11），asm_zh 新指令 `调64`；r10 caller-saved）；
     loopsum 间接调折 49（代码 98,429→98,269 B）；IC1 正例 + `--no-ic` 隔离 + IC2/IC3 负例；ALLNO 加 --no-ic。
23m. Gate 6.42：间接调折 第二步（类44，`--no-ic` 同开关）：`取帧64 rD, [rbp+d]` +（`移64 r10, rD` + `调 r10` 或 `调64 rD`）
     ⟹ `调帧64 [rbp+d]`；`取静64 rax, [rip+d]` + 同 ⟹ `调静64 [rip+d]`；`取64 rD, [rD]` + 同 ⟹ `调64 [rD]`；
     asm_zh 新指令 调静64 / 调帧64 / `调64 [rN]`；IC4（取帧64）/ IC5（取静64）/ IC6（取64）正例。
23n. Gate 6.43：移乘折 ③ 移32 层（类28 同 `--no-sr`）：`移动 r0,K（K=2^p）` + `移32 rT,r0` + `乘 rD,rT`
     （T≠0,4,5；rD∉{0,4,5}；rM==rT；r0/rT 之后死 g6寄死）⟹ `左移 rD,p`；
     loopsum 移乘折 >= 25（实测 25）。
23o. Gate 6.44：压栈折（类45，`--no-pm`）：`取帧64 rD,[rbp+d]` + `压栈 rD` ⟹ `压帧64 [rbp+d]`；
     `取静64 rax,[rip+d]` + `压栈 r0` ⟹ `压静64 [rip+d]`；`取64 rD,[rD]` + `压栈 rD` ⟹ `压栈64 [rD]`
     （rD 之后死 g6寄死(k+1,rD)；两行符线净/行动作净；rD∉{rsp,rbp}；asm_zh 新增 压帧64/压静64/压栈64 = FF /6 push r/m64）；
     loopsum 压栈折 >= 162（实测 162）；PM1/PM2/PM3 正例 + `--no-pm` 隔离 + PMN 负例。
23p. Gate 6.45：载移折 取栈64 变体（类43 同 `--no-fm`）：`取栈64 rS, [rsp+d]` 紧跟 `移64 rD, rS`（rD 非 rsp/rbp；
     rD==rS 或 rS 死 ef寄死；操作数2 [rsp…]；两行符线净/行动作净）⟹ 删两行发 `取栈64 rD, [rsp+d]`；
     loopsum 载移折 >= 479（实测 peep 479 / 全通道 464；全通道 15 处目标移行 元死写 交 G-DCE 删，元死写行 守卫）；SM1 正例 + `--no-fm` 隔离 + SMN1（rS 活拒）/ SMN2（rD=rsp 拒）负例。
23q. Gate 6.46：比帧折（类46，`--no-cm`）：`取帧32 rD, [rbp+d]` 紧跟 `比较32 rD, K`（K 立即数）⟹ `比帧立32 [rbp+d], K`；
     `取帧32 rD, [rbp+d]` 紧跟 `测试 rD, rD` ⟹ `比帧立32 [rbp+d], 0`（32 位 test r,r 与 cmp dword mem,0 六标志等价）；
     rD 纯寄非 rsp/rbp；操作数2 [rbp…]；rD 之后死 ef寄死(k+2,rD)；两行符线净/行动作净；比帧续安 防预置 中文/门45文/行动作 依赖 rD；
     asm_zh 新指令 比帧立32（cmp dword [rbp+disp], imm8/32 = 83/81 /7）；loopsum 比帧折 >= 56（实测 peep 56 / 全通道 56）；
     CM1（比较32）/ CM2（测试）/ CM3（测试 r0,r0 + 置X 路径）正例 + `--no-cm` 隔离 + CMN 负例。
23r. Gate 6.47：载移折 弹栈 / 取静64 变体（类43 同 `--no-fm`）：`弹栈 rS` + `移64 rD, rS` ⟹ `弹栈 rD`；
     `取静64 rax, [rip+d]` + `移64 rD, rax` ⟹ `取静64 rD, [rip+d]`（asm_zh 取静64 目的寄存器泛化）；
     rD 非 rsp/rbp；rD==rS(0) 或 rS 死 ef寄死；两行符线净/行动作净；操作数2 形态校验；含 载移续安 / 元死写行 守卫；
     loopsum 载移折 >= 496（peep）/ 481（全通道；取静64 17 处 + 全通道 元死写 交 G-DCE）；TS1（弹栈）/ SL1（取静64）正例 + `--no-fm` 隔离 + TSN/SLN 负例。
23s. Gate 6.48：比帧折 取静32 变体（类46 同 `--no-cm`）：`取静32 eax, [rip+d]` 紧跟 `比较32 r0, K`（K 立即数）⟹ `比静立32 [rip+d], K`；
     `取静32 eax, [rip+d]` 紧跟 `测试 r0, r0` ⟹ `比静立32 [rip+d], 0`（32 位 test r,r 与 cmp dword [rip+d],0 六标志等价）；
     操作数1 必须 eax；操作数2 [rip+…]；r0 之后死 ef寄死(k+2,0)；两行符线净/行动作净；比帧续安 防预置文依赖；
     输出顺序 `.删 load / .替 / replacement / .删 cmp` 保 RIP 记账；asm_zh 新指令 比静立32（cmp dword [rip+disp], imm = 83/81 /7 modrm 0x3D, tail 1/4）；
     loopsum 比帧折 >= 79（peep）/ 79（全通道）；SJ1（测试）/ SJ2（比较32）正例 + `--no-cm` 隔离 + SJN 负例。
23t. Gate 6.49：压栈折 溢写直压（类45 同 `--no-pm`）：`取帧64 rD,[rbp+d]` + `减栈 8` + `存栈64 [rsp+0], rD`
     （rD 之后死 g6寄死(k+2,rD)；比帧续安 防预置文依赖 + 中删取帧 守卫）⟹ `.删 三行 / .替 压帧64 [rbp+d]`；
     解决 ① 栈spill 先折 减栈/存栈 为 压栈 rD 使 6.44 pm 错过相邻（loopsum 76 处）；
     比帧续安 补：中删!=0 且 行=取帧32/64 ⟹ 拒折（重取扫 删除重复取帧依赖 holder rD，6.49 首版自举拦截点）；
     loopsum 压栈折 >= 194（peep）/ 194（全通道；前 162，+32 溢写直压；后继为 移动/移即/移动64 时不抢，保留 ⑪ 长比折窗口）；
     SP1 正例 + `--no-pm` 隔离 + SPN1（rD 活拒）/ SPN2（存栈寄存器不符拒）负例。
23u. Gate 6.50：浮指令 GPR 掩码识别（g6显名 增纯 XMM 浮名单：浮乘/浮减/浮加/浮除/浮移/浮比较/浮取/浮取帧/浮取栈/浮取静/浮存帧/浮存栈/浮存静/压浮/弹浮/存浮/存单浮/单取帧/单存帧；
     隐式用 GPR 的 整转浮/浮转整/浮转整64/整转浮64/长转浮/浮取参/取浮标 不列；地址若提及 rN 由 行用定 寄掩 / 含寄 保守拦住）
     + 载移折 取静32/宽交叉变体（类43 同 `--no-fm`）：`取静32 eax,[rip+d]` + `移32|64 rD,r0` ⟹ `取静32 rD,[rip+d]`（asm_zh 取静32 目的泛化）；
     `取帧32 rS,[rbp+d]` + `移64 rD,rS` ⟹ `取帧32 rD,[rbp+d]`；`取帧64 rS,[rbp+d]` + `移32 rD,rS` ⟹ `取帧32 rD,[rbp+d]`（低 32 位零扩展同规则）；
     loopsum 载移折 >= 521（peep）/ 506（全通道）；QJ1/X32/X64 正例 + 浮掩码正例（pm/fm）+ `--no-fm`/`--no-pm` 隔离 + 负例（r0 活 / rS 活 / 浮地址引用 r 拒）。
23v. Gate 6.51：g6显名 扩显式算术/移位/位/交换名单（死分析白名单覆盖）：乘/乘64/乘32双/乘即、左移/左移64/逻辑右移/逻辑右移64/算术右移64、
     双左移/双左移64/双右移/双右移64、取反/取反64/按位反/按位反64、位测置/位测清/位测翻(+64)、测试位64/交换/交换64/扫零位/扫置位(+64)；
     隐式 cl 的 右移/算术右移（32 位）与隐式 rax:rdx 的 乘32/乘无64/整除/无符号除 不列；操作数含 rN 仍由 行用定 寄掩 / 含寄 保守拦住；
     loopsum 装填融合 >= 817（peep/全通道）/ 载移折 >= 607（peep）/ 592（全通道）；EF51/FM51/PM51 正例 + --no-ef/--no-fm/--no-pm 隔离 + 5 负例（隐式 cl 算术右移 拒 / 乘32 拒 / 引用 r 拒）。
23w. Gate 6.52：比帧折 64 位变体（类46 同 `--no-cm`）：`取帧64 rD,[rbp+d]` + `比较64 rD,K` ⟹ `比帧立64 [rbp+d], K`；
     `取帧64 rD,[rbp+d]` + `测试64 rD,rD` ⟹ `比帧立64 [rbp+d], 0`；asm_zh 新指令 比帧立64（cmp qword [rbp+disp], imm8/32 = REX.W 83/81 /7）；
     32 位 测试/比较 与 取帧64 不匹配（高 32 位语义不同，保持不折）；loopsum 比帧折 >= 83（peep）/ 83（全通道）；
     BJ641（测试64）/ BJ642（比较64 65）正例 + `--no-cm` 隔离 + BJN1（测试32 配取帧64 拒）/ BJN2（rD 活拒）/ BJN3（比较32 拒）负例。
23x. Gate 6.53：置测折 死物化消除（类36 扩展，`--no-bf` 同关）：4 行形态 `置cc al / 零扩展 eax, al / 测试 r0, r0 / jcc L`
     + r0 在 jcc 后死（ef寄死(k+3, 0)）+ 块净 ⟹ 删前三行，jcc 按 cc×jcc 极性映射为 原标志直接跳
     （零/非零→cc/!cc；小/低跳 恒假删；大等/高等 恒真→跳转；大/高跳→cc；小于等→!cc）；r0 活则保留物化（同 6.19）；
     loopsum 置测折 = 181（不变；字节 96,125→95,453，−672 B）；DF1（为零跳 r0死）/ DF2（小跳 恒假删）/ DF3（大等 恒真跳转）正例 + `--no-bf` 隔离 + 3 负例（r0 活保物化 / 测试非 r0 拒 / 无零扩展拒）。
23y. Gate 6.54：置测死物化 收尾（类36 同 `--no-bf`）：① 映射补 `低于等跳`（bool≤0 ⟺ !cc；置高 逆缺 fallback → `低于等跳`，同 6.20 jk4 语义）；
     ② 活性守卫由 ef寄死 扩为 `ef寄死(k+3,0) || g6寄死(k+3,0)`（CFG 精确死判定）；loopsum 字节 95,453→95,421（−32 B）；
     DF4（置高 + 为零跳 → 低于等跳 删物化）正例 + `--no-bf` 隔离。
23z. Gate 6.55：三改（同一刀）：
     ① g6显名 扩显式内存/帧/栈/字节 指令白名单（取帧符32/64、取64/32/8/取值、存64/32/8/存字节/写字节/读字节、
        压栈64/弹栈64/压帧64/压帧32/压静64/弹栈32、存静立32/64/存帧立64、比帧立32/64/比静立32/64、取参64/取参、
        清零/加指针/加字节/比较字节即/写字符）；隐式 GPR 的 扩展符号/整转浮/浮转整/无符号除/整除/调*/取静符32/写字符立 仍不列；
     ② g6寄死 排 r4/r5（与 ef寄死 同口径：改 rsp/rbp 的指令不参与判死）；
     ③ 6.7 移乘折（类28，--no-sr）①③ 扩展：① `移动 rX,K`（任意 rX 非 rsp/rbp）+ `乘|乘64 rD,rX`；
        rD≠rX、rS==rX；③ `移动 rX,K` + `移32|移64 rT,rX` + `乘|乘64 rD,rT`；rD≠rX、rD≠rT；活性均 `g6寄死 || ef寄死`；
     loopsum：移乘折 25→72（+47；g6显名 解锁 6.7 移乘折③ 35 处 + ①③ 放宽 12 处）、装填融合 817→784（−33，被移乘折抢先）、
     比帧折 83→85、折后死删 48→64、code 95,357→94,973（−384 B）；6.51 装填融合下限随重分配 817→784；
     LM0（移乘折③ r0 / g6显名 解锁）/ LM1（移乘折③ 任意 rX）/ LM2（移乘折① 任意 rX + 乘64）正例 + `--no-sr` 隔离 + 负例（rX 活 / K 非 2^p / rD==rT）。
24a. Gate 6.56：乘 1 恒等消除（类28 移乘折 ① 扩，`--no-sr` 同关）：`移动 rX,1` + `乘|乘64 rD,rX`（rD≠rX；rX 在乘后死）
     ⟹ 删两行（rD 不变；乘写 flags，删须 `旗重写后(乘行)` 成立：后继在首次读 flags 前遇 比较/测试/加减逻辑/移位/乘/取反/比立/栈调整 等
     完整重写 flags 指令；遇任何标号/控流/调用/认不出 拒；部分写 flags（自增/自减/位测系列/测试位/扫零位/扫置位/浮比较/清零）不作安全点；
     置cc 与 移动/取存/压弹/扩展/浮运算 不改 flags）；loopsum：移乘折 72→117（+45；立即缩短 484→453 因 ⑯ 少拆 31 处压弹）、
     字节 94,973→94,493（−480 B）；LM3（`移动 r1,1 / 乘64 r3,r1 / 加64 r0,r3` 删两行）正例 + `--no-sr` 隔离 + 3 负例（flags 未重写（后接 jcc）/ rX 活 / K 非 1 非 2^p）。
24b. Gate 6.57：调用点 caller-saved 死判定三处一致扩（g6块死 / g6寄死 / ef寄死深）：遇 调用/中调用/调系统/间调用 时，
     r==0 或 6<=r<=11（行用定 写集 caller-saved）⟹ 旧值死 返 1；r1/r2 实参寄存器、r12..r15 callee-saved 保守返 0；r3/r4/r5 仍继续扫；
     loopsum：载移折 607→685（+78：取栈64 r0 + 移64 rD,r0 → 取栈64 rD）、移乘折 117→124（+7）、置测折 188→189、条件化约 7→6、
     装填融合 784→779、比帧折 85→86、立即缩短 453→452；代码 94,493→94,109（−384 B）；优化 3884→3957；
     6.51/6.55 装填融合下限随重分配 784→779；
     LM4（装填合 D 经调用 r0 死 → 存帧立32）/ LM5（移乘折① 经调用 r9 死 → 左移）/ LM6（载移折 取栈64 经调用 r0 死 → 取栈64 r6）正例 +
     --no-ef/--no-sr/--no-fm 隔离 + 负例（r1 参寄存器保守 / r3 callee-saved 保守）。
24c. Gate 6.58：修正 6.57 调用死判定过宽 + 纯写名 收窄：
     ① 调用分支（g6块死 / g6寄死 / ef寄死深）收紧为 `r == 0 && 前参装0(k)`：仅 调用前一行 为 参数装载 `移64 r1|r2|r8|r9, r0`
        （r0 被消费作实参）时 判 r0 旧值死；r0 亦可能被 varargs al 计数/内部约定读（例 取址 r13; 移动 r0,1; 调用 .L2213），
        r6..r11 与 r1/r2/r8/r9 参数/callee 身份不确定 ⟹ 一律保守返 0；新 helper 前参装0(行)；
     ② 纯写名 `符号扩展字节` 仅 含逗号（二操作数 `符号扩展字节 rD, [mem]`）才纯写；单操作数 `符号扩展字节 eax` 读 al（隐式）修正；
     loopsum：载移折 685（保留 78 处 取栈64 r0+移64 rD,r0 → 取栈64 rD）、移乘折 117 / 装填融合 784 / 比帧折 85 / 置测折 188 /
     条件化约 7 / 立即缩短 453（回 6.56 值）；优化 3962；代码 94,237 B（vs 6.56 94,493，−256 B；6.57 94,109 不安全）；6.51/6.55 下限 779→784；
     LM4（调系统 前 非参数装载 → 不判死 r0，装填合 D 不折）/ LM5（r9 保守不折）负例 + LM6（取栈64 r0+移64 r1,r0+调系统 → 取栈64 r1）正例 + --no-fm 隔离。
24d. Gate 6.59：比帧折 活性 扩 `ef寄死(k+2, rD) || g6寄死(k+1, rD)`（CFG 精确死判定；原仅 ef寄死）；
     loopsum：比帧折 85→91（+6；取帧32 + 测试 → 比帧立32）、代码 94,237→94,205（−32 B）、优化 3962→3968；
     BJG1（跳转目标多引用 → ef 不追；g6 块死 目标块先写 r0 → 折 比帧立32）正例 + `--no-cm` 隔离 + BJG2（目标块读 r0 → 不折）负例。
24e. Gate 6.60：死分析 活性/调用类 一致补全：
     ① 6.24 装填合 5 处 + 6.35 载移折 活性 `ef寄死` 后加 `|| g6寄死(...)` 备选（CFG 精确死判定；与 6.54/6.59 同口径）；
     ② `调64/调帧64/调静64`（6.41 新增间接调指令）加入 调用类 识别（g6块死/g6寄死/ef寄死深/行用定/旗重写后/环验 等全部 `间调用` 条件）；
     loopsum：装填融合 784→785（+1 存静立32：压栈1/弹栈r0/存静32 → 存静立32，有效行 −2；立即缩短 453→452）；代码 94,205 B（不变）；优化 3968；6.51/6.55 下限 784→785；
     BJT1（多引用跳转目标块先写 r0 → 装填合 存静立32）正例 + `--no-ef` 隔离 + BJT2（目标块读 r0 → 不折）负例。
24f. Gate 6.61：纯写名 白名单 补全 显式「寄存器目的」载入族：
     读字节/取64/取32/取8/取值、取帧符32/64、取栈32、取参64/取参 —— 第一操作数=目的纯寄，源不含目的由 结纯写于/行用定 的寄掩 精确检查；
     死分析（g6寄死/ef寄死）与复制传播 可越过载入并识别目的覆盖 ⟹ 6.35 载移折 + 6.24 装填融合 命中增多；
     loopsum：装填融合 785→791（+6）/ 载移折 685→689（+4）；立即缩短 452→447（−5）；优化 3968→3973；有效行 19575→19560（−15）；代码 94,205→94,173 B（−32）；6.51/6.55 下限 785→791；
     BJF1（取栈64+移64 经 读字节 r0,[r9] 覆盖 r0 ⟹ 载移折）正例 + `--no-fm` 隔离 + BJF2（中间 加64 r1,r0 读 r0 → 不折）负例；
     BJE1（移动 r0,42+比较 r1,r0 经 读字节 r0,[r9] ⟹ 装填合 比较32）正例 + `--no-ef` 隔离 + BJE2（读字节 r0,[r0] 源含目的 → 不折）负例。
24g. Gate 6.62：载重扫 —— 64 位 栈 同址载入 CSE（类47，`--no-lc`；帧相对由既有 6.3 重取扫 覆盖，不重复）：
     基本块（保守线性）内追踪 `取栈64 rD, [rsp+d]` 的地址→持有寄存器掩；`移64 rD,rS` 传播持有；
     同址同宽 load 目的已在持有掩 ⟹ 删（中删）；目的未持有而掩非空（rH）⟹ 替换为 `移64 rD, rH`（中文）；否则登记；
     除 移64 / 取帧64 / 取栈64 外任何指令（标号/控流/调用/侧表/其它）一律清空缓存（绝不跨写内存/写寄存器）；取静64 不纳入；
     loopsum：载重取 68（删 68 条重复 `取栈64`）；代码 94,173→93,821 B（−352 B）；有效行 19560→19492（−68）；运行 LOOPSUM 700000000；
     BLC1（重复 取栈64 同址同目的 + 移64 传播 ⟹ 2 条 CSE）正例 + `--no-lc` 隔离 + BLC2（中间写 r1 → 不折）负例 + BLC3（异址 → 不折）负例。

用法: python -X utf8 scripts/check_opt_gate6.py [--cc qcc_zh_seed.exe]
退出码: 0 = PASS / 1 = RED
"""
import argparse
import hashlib
import io
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from qcc_tmp import tmp_dir  # noqa: E402

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OPT_SRC = os.path.join(REPO, 'srclib', 'opt_zh.jy')
ASM = os.path.join(REPO, 'asm_zh.exe')
FIELDS = {'im': '常量装填折叠', 'sx': '冗余符扩', 'cu': '常量直用'}
NOFLAGS = {'im': '--no-im', 'sx': '--no-sx', 'cu': '--no-cu'}
ALLNO = ['--no-im', '--no-sx', '--no-cu', '--no-dd', '--no-dpp', '--no-rl', '--no-dc', '--no-lp', '--no-tc', '--no-sr', '--no-cf', '--no-cross', '--no-pa', '--no-lf', '--no-ro', '--no-la', '--no-bj', '--no-ie', '--no-bf', '--no-jc', '--no-sl', '--no-ef', '--no-pp', '--no-ls', '--no-mf', '--no-fm', '--no-ic', '--no-pm', '--no-cm', '--no-lc']

CASES = [
    ('常量装填折叠(比较分支)', 'im',
     '_入口:\n'
     '    取帧64 r0, [rbp-8]\n'
     '    减栈 8\n'
     '    存栈64 [rsp+0], r0\n'
     '    移动 r0, 200000000\n'
     '    移64 r3, r0\n'
     '    取栈64 r0, [rsp+0]\n'
     '    加栈 8\n'
     '    比较64 r0, r3\n'
     '    置小 al\n'
     '    零扩展 eax, al\n'
     '    测试 r0, r0\n'
     '    为零跳 .Lout\n'
     '    移动 r0, 0\n'
     '    移64 r3, r0\n'
     '    跳转 .Lend\n'
     '.Lout:\n'
     '    移动 r0, 1\n'
     '    移64 r3, r0\n'
     '.Lend:\n'
     '    返回\n',
     ('比较64 r0, 200000000', '大于等跳 .Lout'), ('置小 al', '测试 r0, r0')),
    ('常量装填折叠(非零跳极性)', 'im',
     '_入口:\n'
     '    取帧64 r0, [rbp-8]\n'
     '    减栈 8\n'
     '    存栈64 [rsp+0], r0\n'
     '    移动 r0, 200000000\n'
     '    移64 r3, r0\n'
     '    取栈64 r0, [rsp+0]\n'
     '    加栈 8\n'
     '    比较64 r0, r3\n'
     '    置小 al\n'
     '    零扩展 eax, al\n'
     '    测试 r0, r0\n'
     '    非零跳 .Lout\n'
     '    移动 r0, 0\n'
     '    移64 r3, r0\n'
     '    跳转 .Lend\n'
     '.Lout:\n'
     '    移动 r0, 1\n'
     '    移64 r3, r0\n'
     '.Lend:\n'
     '    返回\n',
     ('比较64 r0, 200000000', '小跳 .Lout'), ('大于等跳', '置小 al')),
    ('冗余符扩消除', 'sx',
     '_入口:\n'
     '    移动 r1, 1000\n'
     '    符号扩展64 r1, r1\n'
     '    移64 r0, r1\n'
     '    返回\n',
     ('移64 r0, r1',), ('符号扩展64',)),
    ('常量直用', 'cu',
     '_入口:\n'
     '    移动 r1, 1000\n'
     '    取帧64 r0, [rbp-8]\n'
     '    加64 r0, r1\n'
     '    返回\n',
     ('加64 r0, 1000',), ('符号扩展64',)),
]

NEG_CASES = [
    ('负立即数不折', 'im',
     '_入口:\n'
     '    压栈 r0\n'
     '    移动 r0, -1\n'
     '    符号扩展 r0, r0\n'
     '    移64 r3, r0\n'
     '    弹栈 r0\n'
     '    加64 r0, r3\n'
     '    返回\n',
     ('加64 r0, r3',)),
    ('缺 pop 不折', 'im',
     '_入口:\n'
     '    移动 r0, 200000000\n'
     '    移64 r3, r0\n'
     '    加64 r0, r3\n'
     '    返回\n',
     ('移动 r0, 200000000', '移64 r3, r0', '加64 r0, r3')),
    ('rT 活需补装填', 'im',
     '_入口:\n'
     '    压栈 r0\n'
     '    移动 r0, 1000\n'
     '    符号扩展 r0, r0\n'
     '    移64 r3, r0\n'
     '    弹栈 r0\n'
     '    与64 r0, r3\n'
     '    移64 r0, r3\n'
     '    返回\n',
     ('与64 r0, 1000', '移即 r3, 1000', '移64 r0, r3')),
]

PROBE_C = r'''#include <stdio.h>
int main(void) {
    long long a = 123456789;
    int r = 0;
    if (a < 200000000) r |= 1;
    if (a > 200000000) r |= 2;
    if (a <= 123456789) r |= 4;
    if (a >= 123456789) r |= 8;
    if (a == 123456789) r |= 16;
    if (a != 123456789) r |= 32;
    if (a < -1) r |= 64;
    if (a > -1) r |= 128;
    int r2 = 0;
    if (a == 123456789 || a < 0) r2 |= 1;
    if (a != 123456789 || a > 0) r2 |= 2;
    long long i, s = 0;
    for (i = 0; i < 1000; i++) s += (i & 7);
    long long b = (a & 255) + (a | 1) - (a ^ 3) + (a + 1000000);
    printf("G6 %d %d %lld %lld\n", r, r2, s, b);
    return 0;
}
'''


def run(args, cwd=REPO, timeout=120, env=None):
    r = subprocess.run(args, cwd=cwd, env=env, capture_output=True, timeout=timeout)
    return r.returncode, (r.stdout or b'') + (r.stderr or b'')


def counts(text):
    t = text.decode('utf-8', 'replace')
    m = re.search(r'\[中端\] 常量装填折叠 (\d+) / 冗余符扩 (\d+) / 常量直用 (\d+)'
                  r'(?: / 折后死删 (\d+))?(?: / 死压弹对 (\d+))?(?: / 重取消冗 (\d+))?(?: / 复移消 (\d+))?'
                  r'(?: / 窥环提 (\d+))?(?: / 尾调 (\d+))?(?: / 移乘折 (\d+))?(?: / 复移折 (\d+))?(?: / 压弹累折 (\d+))?(?: / 长移折 (\d+))?(?: / 循环旋转 (\d+))?(?: / 环对齐 (\d+))?(?: / 逆跳折 (\d+))?(?: / 布尔物化 (\d+))?(?: / 置测折 (\d+))?(?: / 条件化约 (\d+))?(?: / 存取折 (\d+))?(?: / 装填融合 (\d+))?(?: / 窥栈符扩 (\d+))?(?: / 载符扩 (\d+))?(?: / 移符折 (\d+))?(?: / 载移折 (\d+))?(?: / 间接调折 (\d+))?(?: / 压栈折 (\d+))?(?: / 比帧折 (\d+))?(?: / 载重取 (\d+))?', t)
    if not m:
        return None
    return {'im': int(m.group(1)), 'sx': int(m.group(2)), 'cu': int(m.group(3)),
            'dd': int(m.group(4) or 0), 'dpp': int(m.group(5) or 0), 'rl': int(m.group(6) or 0), 'dc': int(m.group(7) or 0),
            'lp': int(m.group(8) or 0), 'tc': int(m.group(9) or 0), 'sr': int(m.group(10) or 0), 'cf': int(m.group(11) or 0),
            'pa': int(m.group(12) or 0), 'lf': int(m.group(13) or 0), 'ro': int(m.group(14) or 0),
            'la': int(m.group(15) or 0), 'bj': int(m.group(16) or 0), 'ie': int(m.group(17) or 0), 'bf': int(m.group(18) or 0), 'jc': int(m.group(19) or 0), 'sl': int(m.group(20) or 0), 'ef': int(m.group(21) or 0), 'pp': int(m.group(22) or 0), 'ls': int(m.group(23) or 0), 'mf': int(m.group(24) or 0), 'fm': int(m.group(25) or 0), 'ic': int(m.group(26) or 0), 'pm': int(m.group(27) or 0), 'cm': int(m.group(28) or 0), 'lc': int(m.group(29) or 0)}


def sha(p):
    return hashlib.sha256(io.open(p, 'rb').read()).hexdigest()


def active_text(path):
    out = []
    for l in io.open(path, encoding='utf-8').read().splitlines():
        s = l.strip()
        if s.startswith('.删') or s == '.替':
            continue
        out.append(l)
    return '\n'.join(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(REPO, 'qcc_zh_seed.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(REPO, a.cc)
    w = tmp_dir('qcc_gate6')
    opt = os.path.join(w, 'opt_zh.exe')
    rc, out = run([cc, OPT_SRC, '-o', opt], w)
    if rc != 0:
        print('[RED] opt_zh 编译失败 rc=%d %r' % (rc, out[-200:]))
        return 1
    bad = []

    for name, key, body, must, forbid in CASES:
        src = os.path.join(w, 'c_%s.asm' % key)
        io.open(src, 'w', encoding='utf-8', newline='\n').write(body)
        o_all = os.path.join(w, 'c_%s.all.asm' % key)
        rc, out = run([opt, src, '-o', o_all, '--peep-only'])
        c_all = counts(out)
        if rc != 0 or not c_all:
            bad.append('%s: 全开 rc=%d / 计数缺失' % (name, rc))
            continue
        if c_all[key] <= 0:
            bad.append('%s: 负控失败（全开 %s 计数=0，永绿）' % (name, name))
        for k2 in FIELDS:
            if k2 != key and c_all[k2] != 0:
                bad.append('%s: 互不重叠失败（%s 计数=%d）' % (name, FIELDS[k2], c_all[k2]))
        o_off = os.path.join(w, 'c_%s.off.asm' % key)
        rc_off, out_off = run([opt, src, '-o', o_off, '--peep-only', NOFLAGS[key], '--no-bf'])
        c_off = counts(out_off)
        if rc_off != 0 or not c_off or c_off[key] != 0:
            bad.append('%s: %s 后目标类未归零（rc=%d cnt=%s）' % (name, NOFLAGS[key], rc_off, c_off))
        o_base = os.path.join(w, 'c_%s.base.asm' % key)
        rc_b, out_b = run([opt, src, '-o', o_base, '--peep-only'] + ALLNO)
        c_b = counts(out_b)
        if rc_b != 0 or not c_b or any(c_b.values()):
            bad.append('%s: 三全关基线异常（rc=%d cnt=%s）' % (name, rc_b, c_b))
        if os.path.exists(o_off) and os.path.exists(o_base) and sha(o_off) != sha(o_base):
            bad.append('%s: %s 后输出 != 三全关基线（隔离不净）' % (name, NOFLAGS[key]))
        txt = active_text(o_all)
        for s in must:
            if s not in txt:
                bad.append('%s: 缺期望输出 %r' % (name, s))
        for s in forbid:
            if s in txt:
                bad.append('%s: 出现禁止输出 %r' % (name, s))
        exe = os.path.join(w, 'c_%s.exe' % key)
        ra, oa = run([ASM, o_all, '-o', exe])
        if ra != 0:
            bad.append('%s: 全开输出 asm_zh 汇编失败 rc=%d %r' % (name, ra, oa[-120:]))
        print('%-16s 全开=%s 关=%s 汇编rc=%d' % (name, c_all, NOFLAGS[key], ra))

    for name, key, body, must in NEG_CASES:
        src = os.path.join(w, 'n_%s.asm' % key)
        io.open(src, 'w', encoding='utf-8', newline='\n').write(body)
        o = os.path.join(w, 'n_%s.all.asm' % key)
        rc, out = run([opt, src, '-o', o, '--peep-only'])
        c = counts(out)
        if rc != 0 or not c:
            bad.append('%s: rc=%d / 计数缺失' % (name, rc))
            continue
        txt = active_text(o)
        for s in must:
            if s not in txt:
                bad.append('%s: 缺期望输出 %r' % (name, s))
        if name in ('负立即数不折', '缺 pop 不折') and c['im'] != 0:
            bad.append('%s: 保守前提失败（类19=%d 应 0）' % (name, c['im']))
        if name == 'rT 活需补装填' and c['im'] <= 0:
            bad.append('%s: 负控失败（类19=%d 应 >0）' % (name, c['im']))
        exe = os.path.join(w, 'n_%s.exe' % key)
        ra, oa = run([ASM, o, '-o', exe])
        if ra != 0:
            bad.append('%s: asm_zh 汇编失败 rc=%d' % (name, ra))
        print('%-16s 计数=%s 汇编rc=%d' % (name, c, ra))

    # 真实产物：bench/loopsum.c 的 -S --no-meta 文本
    ls = os.path.join(REPO, 'bench', 'loopsum.c')
    if os.path.exists(ls):
        asmout = os.path.join(w, 'ls.asm')
        # C (6b0902bc7) 起 -S 默认走 DCE（与直编同，-S 文本只留入口可达 runtime）⟹ 本判据要测的「二十五 pass 真实产物计数」需 C 前的全量 runtime 文本：
        # 显式 QCC_NO_DCE=1（qcc 既有开关，裁可() 见）—— 测试输入不变，非放宽断言。
        _env = dict(os.environ); _env['QCC_NO_DCE'] = '1'
        rc, out = run([cc, ls, '-S', '--no-meta', '-o', asmout], w, env=_env)
        txt = asmout + '.asm'
        if rc != 0 or not os.path.exists(txt):
            bad.append('真实产物: -S --no-meta 失败 rc=%d' % rc)
        else:
            o_real = os.path.join(w, 'ls.opt.asm')
            rc2, out2 = run([opt, txt, '-o', o_real, '--peep-only'])
            c2 = counts(out2)
            if rc2 != 0 or not c2:
                bad.append('真实产物: 优化器 rc=%d / 缺 [中端] 计数' % rc2)
            else:
                if c2['im'] <= 0 or c2['sx'] <= 0 or c2['cu'] <= 0 or c2['dd'] <= 0 or c2['dpp'] <= 0 or c2['rl'] <= 0 or c2['lp'] <= 0 or c2['tc'] <= 0 or c2['sr'] <= 0 or c2['cf'] <= 0 or c2['pa'] <= 0 or c2['lf'] <= 0 or c2['ro'] <= 0 or c2['la'] <= 0 or c2['bj'] <= 0 or c2['ie'] <= 0 or c2['bf'] <= 0 or c2['jc'] <= 0 or c2['sl'] <= 0 or c2['ef'] <= 0 or c2['pp'] <= 0 or c2['ls'] <= 0 or c2['mf'] <= 0 or c2['fm'] <= 0:
                    bad.append('真实产物: 二十五 pass 未全部命中(含窥环提/尾调/移乘折/复移折/压弹累折/长移折/循环旋转/环对齐/逆跳折/布尔物化/置测折/条件化约/存取折/装填融合/窥栈符扩/载符扩/移符折/载移折) %s' % c2)
                print('真实产物 loopsum (-S --no-meta): %s' % c2)
                if '存→取 转发' not in (out2 or b'').decode('utf-8', 'replace'):
                    bad.append('Gate 6.12: loopsum peep 未启用 跨块转（缺 [跨块] 行）')
                if '比较64 r8, 200000000' not in active_text(o_real) or '比较64 r0, 200000000' in active_text(o_real):
                    bad.append('Gate 6.10: loopsum 长比折 前置移感知未生效（应 比较64 r8, 200000000）')
                if '移64 r3, r8' not in active_text(o_real) or '与64 r3, 7' not in active_text(o_real):
                    bad.append('Gate 6.14: loopsum 长移折未生效（应 移64 r3, r8 / 与64 r3, 7）')
                if active_text(o_real).count('比较64 r8, 200000000') != 2 or '小跳 .L' not in active_text(o_real) or '跳转 .L3361' in active_text(o_real):
                    bad.append('Gate 6.15: loopsum 循环旋转未生效（应头/底各一 比较64 r8, 200000000 + 小跳 .L* + 无 跳转 .L3361）')
                if '大于等跳 .L3362\n.对齐 32\n.L' not in active_text(o_real):
                    bad.append('Gate 6.16: loopsum 主循环 .Lrot 前未对齐（应 大于等跳 .L3362 / .对齐 32 / .L*）')
                if c2['mf'] < 80:
                    bad.append('Gate 6.34: loopsum peep 移符折跨行动作扩展未生效（mf=%d 应 >=80；载移折 6.35 抢先部分）' % c2['mf'])
                if c2['fm'] < 150:
                    bad.append('Gate 6.35: loopsum peep 载移折未生效（fm=%d 应 >=150）' % c2['fm'])
                if c2['ls'] < 140:
                    bad.append('Gate 6.36: loopsum peep 载符扩跨行扩展未生效（ls=%d 应 >=140）' % c2['ls'])
                if c2['mf'] < 100:
                    bad.append('Gate 6.37: loopsum peep 移符折虚拟替换体未生效（mf=%d 应 >=100）' % c2['mf'])
                if c2['pp'] < 6:
                    bad.append('Gate 6.38: loopsum peep 符扩移合并三行融合未生效（pp=%d 应 >=6）' % c2['pp'])
                if c2['fm'] < 190:
                    bad.append('Gate 6.39: loopsum peep 载移折 取帧符32 变体未生效（fm=%d 应 >=190）' % c2['fm'])
                if c2['ls'] < 148:
                    bad.append('Gate 6.40: loopsum peep 载符扩 旋头容忍未生效（ls=%d 应 >=148）' % c2['ls'])
                if c2['ic'] < 49:
                    bad.append('Gate 6.41: loopsum peep 间接调折未生效（ic=%d 应 >=49）' % c2['ic'])
                if c2['sr'] < 25:
                    bad.append('Gate 6.43: loopsum peep 移乘折 ③ 未生效（sr=%d 应 >=25）' % c2['sr'])
                if c2['pm'] < 162:
                    bad.append('Gate 6.44: loopsum peep 压栈折未生效（pm=%d 应 >=162）' % c2['pm'])
                if c2['pm'] < 194:
                    bad.append('Gate 6.49: loopsum peep 压栈折 溢写直压未生效（pm=%d 应 >=194）' % c2['pm'])
                if c2['fm'] < 479:
                    bad.append('Gate 6.45: loopsum peep 载移折 取栈64 变体未生效（fm=%d 应 >=479）' % c2['fm'])
                if c2['fm'] < 496:
                    bad.append('Gate 6.47: loopsum peep 载移折 弹栈/取静64 变体未生效（fm=%d 应 >=496）' % c2['fm'])
                if c2['fm'] < 521:
                    bad.append('Gate 6.50: loopsum peep 载移折 取静32/宽交叉 变体未生效（fm=%d 应 >=521）' % c2['fm'])
                if c2['fm'] < 607:
                    bad.append('Gate 6.51: loopsum peep 载移折 未达新下限（fm=%d 应 >=607）' % c2['fm'])
                if c2['ef'] < 791:
                    bad.append('Gate 6.51/6.55: loopsum peep 装填融合 未达新下限（ef=%d 应 >=791；6.55 移乘折③ 抢先重分配）' % c2['ef'])
                if c2['cm'] < 56:
                    bad.append('Gate 6.46: loopsum peep 比帧折未生效（cm=%d 应 >=56）' % c2['cm'])
                if c2['cm'] < 79:
                    bad.append('Gate 6.48: loopsum peep 比帧折 取静32 变体未生效（cm=%d 应 >=79）' % c2['cm'])
                if c2['cm'] < 83:
                    bad.append('Gate 6.52: loopsum peep 比帧折 64 位变体未生效（cm=%d 应 >=83）' % c2['cm'])
                rexe = os.path.join(w, 'ls.exe')
                ra, oa = run([ASM, o_real, '-o', rexe])
                if ra != 0:
                    bad.append('真实产物: asm_zh 汇编失败 rc=%d' % ra)
                else:
                    rr = subprocess.run([rexe], capture_output=True, timeout=120)
                    so = (rr.stdout or b'').decode('utf-8', 'replace').strip()
                    if rr.returncode != 0 or so != 'LOOPSUM 700000000':
                        bad.append('真实产物: 运行输出异常 rc=%s out=%r' % (rr.returncode, so))
                    else:
                        print('真实产物运行: rc=0 out=%s' % so)
                # 三全关：计数全 0
                o0 = os.path.join(w, 'ls.base.asm')
                rc0, out0 = run([opt, txt, '-o', o0, '--peep-only'] + ALLNO)
                c0 = counts(out0)
                if rc0 != 0 or not c0 or any(c0.values()):
                    bad.append('真实产物: 三全关计数非零 rc=%d cnt=%s' % (rc0, c0))
                # 单关反证：--no-im 只关类19
                o1 = os.path.join(w, 'ls.noim.asm')
                rc1, out1 = run([opt, txt, '-o', o1, '--peep-only', '--no-im'])
                c1 = counts(out1)
                if rc1 != 0 or not c1 or c1['im'] != 0 or c1['sx'] <= 0 or c1['cu'] <= 0 or c1['dd'] <= 0 or c1['dpp'] <= 0:
                    bad.append('真实产物: --no-im 未只关类19 cnt=%s' % c1)
                # 单关反证：--no-sx 只关类20
                o2 = os.path.join(w, 'ls.nosx.asm')
                rc2b, out2b = run([opt, txt, '-o', o2, '--peep-only', '--no-sx'])
                c2b = counts(out2b)
                if rc2b != 0 or not c2b or c2b['sx'] != 0 or c2b['im'] <= 0 or c2b['cu'] <= 0 or c2b['dd'] <= 0 or c2b['dpp'] <= 0:
                    bad.append('真实产物: --no-sx 未只关类20 cnt=%s' % c2b)
                # 单关反证：--no-cu 只关类21
                o3 = os.path.join(w, 'ls.nocu.asm')
                rc3, out3 = run([opt, txt, '-o', o3, '--peep-only', '--no-cu'])
                c3 = counts(out3)
                if rc3 != 0 or not c3 or c3['cu'] != 0 or c3['im'] <= 0 or c3['sx'] <= 0 or c3['dpp'] <= 0:
                    bad.append('真实产物: --no-cu 未只关类21 cnt=%s' % c3)
                # 单关反证：--no-dd 只关类22
                o4 = os.path.join(w, 'ls.nodd.asm')
                rc4, out4 = run([opt, txt, '-o', o4, '--peep-only', '--no-dd'])
                c4 = counts(out4)
                if rc4 != 0 or not c4 or c4['dd'] != 0 or c4['im'] <= 0 or c4['sx'] <= 0 or c4['cu'] <= 0 or c4['dpp'] <= 0:
                    bad.append('真实产物: --no-dd 未只关类22 cnt=%s' % c4)
                # 单关反证：--no-dpp 只关类23
                o5 = os.path.join(w, 'ls.nodpp.asm')
                rc5, out5 = run([opt, txt, '-o', o5, '--peep-only', '--no-dpp'])
                c5 = counts(out5)
                if rc5 != 0 or not c5 or c5['dpp'] != 0 or c5['im'] <= 0 or c5['sx'] <= 0 or c5['cu'] <= 0 or c5['dd'] <= 0 or c5['rl'] <= 0:
                    bad.append('真实产物: --no-dpp 未只关类23 cnt=%s' % c5)
                # 单关反证：--no-rl 只关类24
                o6 = os.path.join(w, 'ls.norl.asm')
                rc6, out6 = run([opt, txt, '-o', o6, '--peep-only', '--no-rl'])
                c6 = counts(out6)
                if rc6 != 0 or not c6 or c6['rl'] != 0 or c6['im'] <= 0 or c6['sx'] <= 0 or c6['cu'] <= 0 or c6['dd'] <= 0 or c6['dpp'] <= 0:
                    bad.append('真实产物: --no-rl 未只关类24 cnt=%s' % c6)
                # 单关反证：--no-lp 只关窥环提
                o7 = os.path.join(w, 'ls.nolp.asm')
                rc7, out7 = run([opt, txt, '-o', o7, '--peep-only', '--no-lp'])
                c7 = counts(out7)
                if rc7 != 0 or not c7 or c7['lp'] != 0 or c7['im'] <= 0 or c7['sx'] <= 0 or c7['cu'] <= 0 or c7['dd'] <= 0 or c7['dpp'] <= 0 or c7['rl'] <= 0:
                    bad.append('真实产物: --no-lp 未只关窥环提 cnt=%s' % c7)
                # 单关反证：--no-tc 只关尾调
                o8 = os.path.join(w, 'ls.notc.asm')
                rc8, out8 = run([opt, txt, '-o', o8, '--peep-only', '--no-tc'])
                c8 = counts(out8)
                if rc8 != 0 or not c8 or c8['tc'] != 0 or c8['im'] <= 0 or c8['sx'] <= 0 or c8['cu'] <= 0 or c8['dd'] <= 0 or c8['dpp'] <= 0 or c8['rl'] <= 0 or c8['lp'] <= 0:
                    bad.append('真实产物: --no-tc 未只关尾调 cnt=%s' % c8)
                # 单关反证：--no-sr 只关移乘折
                o9 = os.path.join(w, 'ls.nosr.asm')
                rc9, out9 = run([opt, txt, '-o', o9, '--peep-only', '--no-sr'])
                c9 = counts(out9)
                if rc9 != 0 or not c9 or c9['sr'] != 0 or c9['im'] <= 0 or c9['sx'] <= 0 or c9['cu'] <= 0 or c9['dd'] <= 0 or c9['dpp'] <= 0 or c9['rl'] <= 0 or c9['lp'] <= 0 or c9['tc'] <= 0:
                    bad.append('真实产物: --no-sr 未只关移乘折 cnt=%s' % c9)
                # 单关反证：--no-cf 只关复移折
                o10 = os.path.join(w, 'ls.nocf.asm')
                rc10, out10 = run([opt, txt, '-o', o10, '--peep-only', '--no-cf'])
                c10 = counts(out10)
                if rc10 != 0 or not c10 or c10['cf'] != 0 or c10['im'] <= 0 or c10['sx'] <= 0 or c10['cu'] <= 0 or c10['dd'] <= 0 or c10['dpp'] <= 0 or c10['rl'] <= 0 or c10['lp'] <= 0 or c10['tc'] <= 0 or c10['sr'] <= 0:
                    bad.append('真实产物: --no-cf 未只关复移折 cnt=%s' % c10)
                # 单关反证：--no-pa 只关压弹累折
                o11 = os.path.join(w, 'ls.nopa.asm')
                rc11, out11 = run([opt, txt, '-o', o11, '--peep-only', '--no-pa'])
                c11 = counts(out11)
                if rc11 != 0 or not c11 or c11['pa'] != 0 or c11['im'] <= 0 or c11['sx'] <= 0 or c11['cu'] <= 0 or c11['dd'] <= 0 or c11['dpp'] <= 0 or c11['rl'] <= 0 or c11['lp'] <= 0 or c11['tc'] <= 0 or c11['sr'] <= 0 or c11['cf'] <= 0:
                    bad.append('真实产物: --no-pa 未只关压弹累折 cnt=%s' % c11)
                # 单关反证：--no-lf 只关长移折
                o12 = os.path.join(w, 'ls.nolf.asm')
                rc12, out12 = run([opt, txt, '-o', o12, '--peep-only', '--no-lf'])
                c12 = counts(out12)
                if rc12 != 0 or not c12 or c12['lf'] != 0 or c12['im'] <= 0 or c12['sx'] <= 0 or c12['cu'] <= 0 or c12['dd'] <= 0 or c12['dpp'] <= 0 or c12['rl'] <= 0 or c12['lp'] <= 0 or c12['tc'] <= 0 or c12['sr'] <= 0 or c12['cf'] <= 0 or c12['pa'] <= 0:
                    bad.append('真实产物: --no-lf 未只关长移折 cnt=%s' % c12)
                # 单关反证：--no-ro 只关循环旋转
                o13 = os.path.join(w, 'ls.noro.asm')
                rc13, out13 = run([opt, txt, '-o', o13, '--peep-only', '--no-ro'])
                c13 = counts(out13)
                if rc13 != 0 or not c13 or c13['ro'] != 0 or c13['im'] <= 0 or c13['sx'] <= 0 or c13['cu'] <= 0 or c13['dd'] <= 0 or c13['dpp'] <= 0 or c13['rl'] <= 0 or c13['lp'] <= 0 or c13['tc'] <= 0 or c13['sr'] <= 0 or c13['cf'] <= 0 or c13['pa'] <= 0 or c13['lf'] <= 0 or '跳转 .L3361' not in active_text(o13):
                    bad.append('真实产物: --no-ro 未只关循环旋转 cnt=%s' % c13)
                # 单关反证：--no-la 只关环对齐
                o14 = os.path.join(w, 'ls.nola.asm')
                rc14, out14 = run([opt, txt, '-o', o14, '--peep-only', '--no-la'])
                c14 = counts(out14)
                if rc14 != 0 or not c14 or c14['la'] != 0 or c14['ro'] <= 0 or '.对齐 32' in active_text(o14) or c14['im'] <= 0 or c14['sx'] <= 0 or c14['cu'] <= 0 or c14['dd'] <= 0 or c14['dpp'] <= 0 or c14['rl'] <= 0 or c14['lp'] <= 0 or c14['tc'] <= 0 or c14['sr'] <= 0 or c14['cf'] <= 0 or c14['pa'] <= 0 or c14['lf'] <= 0:
                    bad.append('真实产物: --no-la 未只关环对齐 cnt=%s' % c14)
                # 单关反证：--no-bj 只关逆跳折
                o15 = os.path.join(w, 'ls.nobj.asm')
                rc15, out15 = run([opt, txt, '-o', o15, '--peep-only', '--no-bj'])
                c15 = counts(out15)
                if rc15 != 0 or not c15 or c15['bj'] != 0 or c15['ro'] <= 0 or c15['la'] <= 0 or c15['im'] <= 0 or c15['sx'] <= 0 or c15['cu'] <= 0 or c15['dd'] <= 0 or c15['dpp'] <= 0 or c15['rl'] <= 0 or c15['lp'] <= 0 or c15['tc'] <= 0 or c15['sr'] <= 0 or c15['cf'] <= 0 or c15['pa'] <= 0 or c15['lf'] <= 0 or c15['ie'] <= 0:
                    bad.append('真实产物: --no-bj 未只关逆跳折 cnt=%s' % c15)
                # 单关反证：--no-ie 只关布尔物化
                o16 = os.path.join(w, 'ls.noie.asm')
                rc16, out16 = run([opt, txt, '-o', o16, '--peep-only', '--no-ie'])
                c16 = counts(out16)
                if rc16 != 0 or not c16 or c16['ie'] != 0 or c16['bf'] <= 0 or c16['ro'] <= 0 or c16['la'] <= 0 or c16['bj'] <= 0 or c16['im'] <= 0 or c16['sx'] <= 0 or c16['cu'] <= 0 or c16['dd'] <= 0 or c16['dpp'] <= 0 or c16['rl'] <= 0 or c16['lp'] <= 0 or c16['tc'] <= 0 or c16['sr'] <= 0 or c16['cf'] <= 0 or c16['pa'] <= 0 or c16['lf'] <= 0:
                    bad.append('真实产物: --no-ie 未只关布尔物化 cnt=%s' % c16)
                # 单关反证：--no-bf 只关置测折
                o17 = os.path.join(w, 'ls.nobf.asm')
                rc17, out17 = run([opt, txt, '-o', o17, '--peep-only', '--no-bf'])
                c17 = counts(out17)
                if rc17 != 0 or not c17 or c17['bf'] != 0 or c17['jc'] <= 0 or c17['ie'] <= 0 or c17['ro'] <= 0 or c17['la'] <= 0 or c17['bj'] <= 0 or c17['im'] <= 0 or c17['sx'] <= 0 or c17['cu'] <= 0 or c17['dd'] <= 0 or c17['dpp'] <= 0 or c17['rl'] <= 0 or c17['lp'] <= 0 or c17['tc'] <= 0 or c17['sr'] <= 0 or c17['cf'] <= 0 or c17['pa'] <= 0 or c17['lf'] <= 0:
                    bad.append('真实产物: --no-bf 未只关置测折 cnt=%s' % c17)
                # 单关反证：--no-jc 只关条件化约
                o18 = os.path.join(w, 'ls.nojc.asm')
                rc18, out18 = run([opt, txt, '-o', o18, '--peep-only', '--no-jc'])
                c18 = counts(out18)
                if rc18 != 0 or not c18 or c18['jc'] != 0 or c18['sl'] <= 0 or c18['bf'] <= 0 or c18['ie'] <= 0 or c18['ro'] <= 0 or c18['la'] <= 0 or c18['bj'] <= 0 or c18['im'] <= 0 or c18['sx'] <= 0 or c18['cu'] <= 0 or c18['dd'] <= 0 or c18['dpp'] <= 0 or c18['rl'] <= 0 or c18['lp'] <= 0 or c18['tc'] <= 0 or c18['sr'] <= 0 or c18['cf'] <= 0 or c18['pa'] <= 0 or c18['lf'] <= 0:
                    bad.append('真实产物: --no-jc 未只关条件化约 cnt=%s' % c18)
                # 单关反证：--no-sl 只关存取同址折
                o19 = os.path.join(w, 'ls.nosl.asm')
                rc19, out19 = run([opt, txt, '-o', o19, '--peep-only', '--no-sl'])
                c19 = counts(out19)
                if rc19 != 0 or not c19 or c19['sl'] != 0 or c19['jc'] <= 0 or c19['bf'] <= 0 or c19['ie'] <= 0 or c19['ro'] <= 0 or c19['la'] <= 0 or c19['bj'] <= 0 or c19['im'] <= 0 or c19['sx'] <= 0 or c19['cu'] <= 0 or c19['dd'] <= 0 or c19['dpp'] <= 0 or c19['rl'] <= 0 or c19['lp'] <= 0 or c19['tc'] <= 0 or c19['sr'] <= 0 or c19['cf'] <= 0 or c19['pa'] <= 0 or c19['lf'] <= 0 or c19['ef'] <= 0 or c19['pp'] <= 0:
                    bad.append('真实产物: --no-sl 未只关存取折 cnt=%s' % c19)
                # 单关反证：--no-ef 只关装填融合
                o20 = os.path.join(w, 'ls.noef.asm')
                rc20, out20 = run([opt, txt, '-o', o20, '--peep-only', '--no-ef'])
                c20 = counts(out20)
                if rc20 != 0 or not c20 or c20['ef'] != 0 or c20['sl'] <= 0 or c20['jc'] <= 0 or c20['bf'] <= 0 or c20['ie'] <= 0 or c20['ro'] <= 0 or c20['la'] <= 0 or c20['bj'] <= 0 or c20['im'] <= 0 or c20['sx'] <= 0 or c20['cu'] <= 0 or c20['dd'] <= 0 or c20['dpp'] <= 0 or c20['rl'] <= 0 or c20['lp'] <= 0 or c20['tc'] <= 0 or c20['sr'] <= 0 or c20['cf'] <= 0 or c20['pa'] <= 0 or c20['lf'] <= 0 or c20['pp'] <= 0:
                    bad.append('真实产物: --no-ef 未只关装填融合 cnt=%s' % c20)
                # 单关反证：--no-pp 只关窥栈符扩
                o21 = os.path.join(w, 'ls.nopp.asm')
                rc21, out21 = run([opt, txt, '-o', o21, '--peep-only', '--no-pp'])
                c21 = counts(out21)
                if rc21 != 0 or not c21 or c21['pp'] != 0 or c21['ef'] <= 0 or c21['sl'] <= 0 or c21['jc'] <= 0 or c21['bf'] <= 0 or c21['ie'] <= 0 or c21['ro'] <= 0 or c21['la'] <= 0 or c21['bj'] <= 0 or c21['im'] <= 0 or c21['sx'] <= 0 or c21['cu'] <= 0 or c21['dd'] <= 0 or c21['dpp'] <= 0 or c21['rl'] <= 0 or c21['lp'] <= 0 or c21['tc'] <= 0 or c21['sr'] <= 0 or c21['cf'] <= 0 or c21['pa'] <= 0 or c21['lf'] <= 0 or c21['ls'] <= 0:
                    bad.append('真实产物: --no-pp 未只关窥栈符扩 cnt=%s' % c21)
                # 单关反证：--no-ls 只关载符扩
                o22 = os.path.join(w, 'ls.nols.asm')
                rc22, out22 = run([opt, txt, '-o', o22, '--peep-only', '--no-ls'])
                c22 = counts(out22)
                if rc22 != 0 or not c22 or c22['ls'] != 0 or c22['pp'] <= 0 or c22['ef'] <= 0 or c22['sl'] <= 0 or c22['jc'] <= 0 or c22['bf'] <= 0 or c22['ie'] <= 0 or c22['ro'] <= 0 or c22['la'] <= 0 or c22['bj'] <= 0 or c22['im'] <= 0 or c22['sx'] <= 0 or c22['cu'] <= 0 or c22['dd'] <= 0 or c22['dpp'] <= 0 or c22['rl'] <= 0 or c22['lp'] <= 0 or c22['tc'] <= 0 or c22['sr'] <= 0 or c22['cf'] <= 0 or c22['pa'] <= 0 or c22['lf'] <= 0 or c22['mf'] <= 0:
                    bad.append('真实产物: --no-ls 未只关载符扩 cnt=%s' % c22)
                # 单关反证：--no-mf 只关移符折
                o23 = os.path.join(w, 'ls.nomf.asm')
                rc23, out23 = run([opt, txt, '-o', o23, '--peep-only', '--no-mf'])
                c23 = counts(out23)
                if rc23 != 0 or not c23 or c23['mf'] != 0 or c23['fm'] <= 0 or c23['ls'] <= 0 or c23['pp'] <= 0 or c23['ef'] <= 0 or c23['sl'] <= 0 or c23['jc'] <= 0 or c23['bf'] <= 0 or c23['ie'] <= 0 or c23['ro'] <= 0 or c23['la'] <= 0 or c23['bj'] <= 0 or c23['im'] <= 0 or c23['sx'] <= 0 or c23['cu'] <= 0 or c23['dd'] <= 0 or c23['dpp'] <= 0 or c23['rl'] <= 0 or c23['lp'] <= 0 or c23['tc'] <= 0 or c23['sr'] <= 0 or c23['cf'] <= 0 or c23['pa'] <= 0 or c23['lf'] <= 0:
                    bad.append('真实产物: --no-mf 未只关移符折 cnt=%s' % c23)
                # 单关反证：--no-fm 只关载移折
                o24 = os.path.join(w, 'ls.nofm.asm')
                rc24, out24 = run([opt, txt, '-o', o24, '--peep-only', '--no-fm'])
                c24 = counts(out24)
                if rc24 != 0 or not c24 or c24['fm'] != 0 or c24['mf'] <= 0 or c24['ls'] <= 0 or c24['pp'] <= 0 or c24['ef'] <= 0 or c24['sl'] <= 0 or c24['jc'] <= 0 or c24['bf'] <= 0 or c24['ie'] <= 0 or c24['ro'] <= 0 or c24['la'] <= 0 or c24['bj'] <= 0 or c24['im'] <= 0 or c24['sx'] <= 0 or c24['cu'] <= 0 or c24['dd'] <= 0 or c24['dpp'] <= 0 or c24['rl'] <= 0 or c24['lp'] <= 0 or c24['tc'] <= 0 or c24['sr'] <= 0 or c24['cf'] <= 0 or c24['pa'] <= 0 or c24['lf'] <= 0:
                    bad.append('真实产物: --no-fm 未只关载移折 cnt=%s' % c24)
                # 单关反证：--no-ie 后 bj 等仍 >0（已并入上条）

    # 真实产物（带元数据全通道）：LSP 行动作替换路径 + 复移消（dc）
    if os.path.exists(ls):
        asmout2 = os.path.join(w, 'lsm.asm')
        _env2 = dict(os.environ); _env2['QCC_NO_DCE'] = '1'
        rc, out = run([cc, ls, '-S', '-o', asmout2], w, env=_env2)
        txtm = asmout2 + '.asm'
        if rc != 0 or not os.path.exists(txtm):
            bad.append('真实产物(全通道): -S 失败 rc=%d' % rc)
        else:
            om = os.path.join(w, 'lsm.full.asm')
            rc2, out2 = run([opt, txtm, '-o', om])
            cm = counts(out2)
            if rc2 != 0 or not cm:
                bad.append('真实产物(全通道): 优化器 rc=%d / 缺 [中端] 计数' % rc2)
            else:
                if cm['im'] <= 0 or cm['sx'] <= 0 or cm['cu'] <= 0 or cm['dd'] <= 0 or cm['dpp'] <= 0 or cm['rl'] <= 0 or cm['dc'] <= 0 or cm['lp'] <= 0 or cm['tc'] <= 0 or cm['sr'] <= 0 or cm['cf'] <= 0 or cm['pa'] <= 0 or cm['lf'] <= 0 or cm['ro'] <= 0 or cm['la'] <= 0 or cm['bj'] <= 0 or cm['ie'] <= 0 or cm['bf'] <= 0 or cm['jc'] <= 0 or cm['sl'] <= 0 or cm['ef'] <= 0 or cm['pp'] <= 0 or cm['ls'] <= 0 or cm['mf'] <= 0 or cm['fm'] <= 0:
                    bad.append('真实产物(全通道): 二十六类未全部命中(含窥环提/尾调/移乘折/复移折/压弹累折/长移折/循环旋转/环对齐/逆跳折/布尔物化/置测折/条件化约/存取折/装填融合/窥栈符扩/载符扩/移符折/载移折) %s' % cm)
                if cm['mf'] < 80:
                    bad.append('Gate 6.34: loopsum 全通道 移符折跨行动作扩展未生效（mf=%d 应 >=80；载移折 6.35 抢先部分）' % cm['mf'])
                if cm['fm'] < 150:
                    bad.append('Gate 6.35: loopsum 全通道 载移折未生效（fm=%d 应 >=150）' % cm['fm'])
                if cm['ls'] < 140:
                    bad.append('Gate 6.36: loopsum 全通道 载符扩跨行扩展未生效（ls=%d 应 >=140）' % cm['ls'])
                if cm['mf'] < 100:
                    bad.append('Gate 6.37: loopsum 全通道 移符折虚拟替换体未生效（mf=%d 应 >=100）' % cm['mf'])
                if cm['pp'] < 6:
                    bad.append('Gate 6.38: loopsum 全通道 符扩移合并三行融合未生效（pp=%d 应 >=6）' % cm['pp'])
                if cm['fm'] < 190:
                    bad.append('Gate 6.39: loopsum 全通道 载移折 取帧符32 变体未生效（fm=%d 应 >=190）' % cm['fm'])
                if cm['ls'] < 148:
                    bad.append('Gate 6.40: loopsum 全通道 载符扩 旋头容忍未生效（ls=%d 应 >=148）' % cm['ls'])
                if cm['ic'] < 40:
                    bad.append('Gate 6.41: loopsum 全通道 间接调折未生效（ic=%d 应 >=40）' % cm['ic'])
                if cm['sr'] < 25:
                    bad.append('Gate 6.43: loopsum 全通道 移乘折 ③ 未生效（sr=%d 应 >=25）' % cm['sr'])
                if cm['pm'] < 162:
                    bad.append('Gate 6.44: loopsum 全通道 压栈折未生效（pm=%d 应 >=162）' % cm['pm'])
                if cm['pm'] < 194:
                    bad.append('Gate 6.49: loopsum 全通道 压栈折 溢写直压未生效（pm=%d 应 >=194）' % cm['pm'])
                if cm['fm'] < 464:
                    bad.append('Gate 6.45: loopsum 全通道 载移折 取栈64 变体未生效（fm=%d 应 >=464）' % cm['fm'])
                if cm['fm'] < 481:
                    bad.append('Gate 6.47: loopsum 全通道 载移折 弹栈/取静64 变体未生效（fm=%d 应 >=481）' % cm['fm'])
                if cm['fm'] < 506:
                    bad.append('Gate 6.50: loopsum 全通道 载移折 取静32/宽交叉 变体未生效（fm=%d 应 >=506）' % cm['fm'])
                if cm['fm'] < 592:
                    bad.append('Gate 6.51: loopsum 全通道 载移折 未达新下限（fm=%d 应 >=592）' % cm['fm'])
                if cm['ef'] < 791:
                    bad.append('Gate 6.51/6.55: loopsum 全通道 装填融合 未达新下限（ef=%d 应 >=791；6.55 移乘折③ 抢先重分配）' % cm['ef'])
                if cm['cm'] < 56:
                    bad.append('Gate 6.46: loopsum 全通道 比帧折未生效（cm=%d 应 >=56）' % cm['cm'])
                if cm['cm'] < 79:
                    bad.append('Gate 6.48: loopsum 全通道 比帧折 取静32 变体未生效（cm=%d 应 >=79）' % cm['cm'])
                if cm['cm'] < 83:
                    bad.append('Gate 6.52: loopsum 全通道 比帧折 64 位变体未生效（cm=%d 应 >=83）' % cm['cm'])
                print('真实产物 loopsum 全通道: %s' % cm)
                mrexe = os.path.join(w, 'lsm.exe')
                rma, moa = run([ASM, om, '-o', mrexe])
                if rma != 0:
                    bad.append('真实产物(全通道): asm_zh 汇编失败 rc=%d' % rma)
                else:
                    rmr = subprocess.run([mrexe], capture_output=True, timeout=120)
                    mso = (rmr.stdout or b'').decode('utf-8', 'replace').strip()
                    if rmr.returncode != 0 or mso != 'LOOPSUM 700000000':
                        bad.append('真实产物(全通道): 运行异常 rc=%s out=%r' % (rmr.returncode, mso))
                om2 = os.path.join(w, 'lsm.nodc.asm')
                rc3, out3 = run([opt, txtm, '-o', om2, '--no-dc'])
                cm3 = counts(out3)
                if rc3 != 0 or not cm3 or cm3['dc'] != 0 or cm3['im'] <= 0 or cm3['sx'] <= 0 or cm3['cu'] <= 0 or cm3['dd'] <= 0 or cm3['dpp'] <= 0 or cm3['rl'] <= 0:
                    bad.append('真实产物(全通道): --no-dc 未只关类25 cnt=%s' % cm3)

    # ===== Gate 6.2：折后死删（dd）/ 死压弹对（dpp）专项 =====
    DD_BODY = ('_入口:\n'
               '    移动 r1, 1000\n'
               '    取帧64 r0, [rbp-8]\n'
               '    加64 r0, r1\n'
               '    返回\n')
    src = os.path.join(w, 'dd.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(DD_BODY)
    o = os.path.join(w, 'dd.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    rawtxt = io.open(o, encoding='utf-8').read()
    act = active_text(o)
    if rc != 0 or not c or c['cu'] < 1 or c['dd'] < 1:
        bad.append('折后死删: 全开计数异常 rc=%d cnt=%s' % (rc, c))
    if '.删     移动 r1, 1000' not in rawtxt or '移动 r1, 1000' in act:
        bad.append('折后死删: 未删除死装填行 / 仍活跃')
    if '加64 r0, 1000' not in act:
        bad.append('折后死删: 折叠后操作数缺失')
    o_nd = os.path.join(w, 'dd.nodd.asm')
    rc, out = run([opt, src, '-o', o_nd, '--peep-only', '--no-dd'])
    c2 = counts(out)
    act2 = active_text(o_nd)
    if rc != 0 or not c2 or c2['dd'] != 0 or c2['cu'] < 1 or '移动 r1, 1000' not in act2:
        bad.append('折后死删: --no-dd 隔离失败 rc=%d cnt=%s' % (rc, c2))
    o_nc = os.path.join(w, 'dd.nocu.asm')
    rc, out = run([opt, src, '-o', o_nc, '--peep-only', '--no-cu'])
    c3 = counts(out)
    if rc != 0 or not c3 or c3['cu'] != 0 or c3['dd'] != 0:
        bad.append('折后死删: --no-cu 时不应有折后死删 cnt=%s' % c3)
    print('折后死删  全开=%s 关dd=%s 关cu=%s' % (c, c2, c3))

    DPP_BODY = ('_入口:\n'
                '    取帧32 r0, [rbp-8]\n'
                '    压栈 r0\n'
                '    移动 r0, 1000\n'
                '    取帧64 r0, [rbp-16]\n'
                '    存帧64 [rbp-16], r0\n'
                '    弹栈 r0\n'
                '    跳转 .Lout\n'
                '.Lout:\n'
                '    取帧64 r0, [rbp-8]\n'
                '    返回\n')
    src = os.path.join(w, 'dpp.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(DPP_BODY)
    o = os.path.join(w, 'dpp.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    rawtxt = io.open(o, encoding='utf-8').read()
    act = active_text(o)
    if rc != 0 or not c or c['dpp'] < 1:
        bad.append('死压弹对(压栈/弹栈): 全开计数异常 rc=%d cnt=%s' % (rc, c))
    if '.删     压栈 r0' not in rawtxt or '.删     弹栈 r0' not in rawtxt or '压栈 r0' in act or '弹栈 r0' in act:
        bad.append('死压弹对(压栈/弹栈): 未成对删除')
    o_off = os.path.join(w, 'dpp.nodpp.asm')
    rc, out = run([opt, src, '-o', o_off, '--peep-only', '--no-dpp'])
    c2 = counts(out)
    act2 = active_text(o_off)
    o_base = os.path.join(w, 'dpp.base.asm')
    rc_b, out_b = run([opt, src, '-o', o_base, '--peep-only'] + ALLNO)
    c_b = counts(out_b)
    if rc != 0 or not c2 or c2['dpp'] != 0 or '压栈 r0' not in act2 or '弹栈 r0' not in act2:
        bad.append('死压弹对: --no-dpp 隔离失败 rc=%d cnt=%s' % (rc, c2))
    if rc_b != 0 or not c_b or any(c_b.values()) or sha(o_off) != sha(o_base):
        bad.append('死压弹对: --no-dpp 输出 != 全关基线 cnt=%s' % c_b)
    rexe = os.path.join(w, 'dpp.exe')
    ra, _ = run([ASM, o, '-o', rexe])
    if ra != 0:
        bad.append('死压弹对: asm_zh 汇编失败 rc=%d' % ra)
    print('死压弹对(压栈) 全开=%s 关dpp=%s' % (c, c2))

    DPP_RAW_BODY = ('_入口:\n'
                    '    取帧64 r0, [rbp-8]\n'
                    '    减栈 8\n'
                    '    存栈64 [rsp+0], r0\n'
                    '    取帧64 r0, [rbp-16]\n'
                    '    取栈64 r0, [rsp+0]\n'
                    '    加栈 8\n'
                    '    跳转 .Lout\n'
                    '.Lout:\n'
                    '    取帧64 r0, [rbp-8]\n'
                    '    返回\n')
    src = os.path.join(w, 'dppraw.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(DPP_RAW_BODY)
    o = os.path.join(w, 'dppraw.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    rawtxt = io.open(o, encoding='utf-8').read()
    if rc != 0 or not c or c['dpp'] < 1 or '.删     减栈 8' not in rawtxt or '.删     加栈 8' not in rawtxt:
        bad.append('死压弹对(减栈/存栈): 全开异常 rc=%d cnt=%s' % (rc, c))
    rexe = os.path.join(w, 'dppraw.exe')
    ra, _ = run([ASM, o, '-o', rexe])
    if ra != 0:
        bad.append('死压弹对(减栈/存栈): asm_zh 汇编失败 rc=%d' % ra)
    print('死压弹对(减栈) 全开=%s' % c)

    # 负例：弹后 rX 仍活 / 中段碰栈/取址 → 不得删
    DPP_LIVE = ('_入口:\n'
                '    取帧32 r0, [rbp-8]\n'
                '    压栈 r0\n'
                '    移动 r0, 1000\n'
                '    取帧64 r0, [rbp-16]\n'
                '    弹栈 r0\n'
                '    跳转 .Lout\n'
                '.Lout:\n'
                '    加64 r0, 1\n'
                '    返回\n')
    src = os.path.join(w, 'dpplive.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(DPP_LIVE)
    o = os.path.join(w, 'dpplive.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    act = active_text(o)
    if rc != 0 or not c or c['dpp'] != 0 or '压栈 r0' not in act or '弹栈 r0' not in act:
        bad.append('死压弹对 负例(弹后活): 误删 cnt=%s' % c)
    DPP_RSP = ('_入口:\n'
               '    取帧32 r0, [rbp-8]\n'
               '    压栈 r0\n'
               '    取址 r13, [rsp+0]\n'
               '    弹栈 r0\n'
               '    跳转 .Lout\n'
               '.Lout:\n'
               '    取帧64 r0, [rbp-8]\n'
               '    返回\n')
    src = os.path.join(w, 'dpprsp.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(DPP_RSP)
    o = os.path.join(w, 'dpprsp.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    act = active_text(o)
    if rc != 0 or not c or c['dpp'] != 0 or '压栈 r0' not in act or '弹栈 r0' not in act:
        bad.append('死压弹对 负例(中段取址/rsp): 误删 cnt=%s' % c)
    print('死压弹对负例: live/rsp dpp=0')

    # ===== Gate 6.3：同块重复取帧消冗（rl）专项 =====
    RL1 = ('_入口:\n'
           '    取帧64 r0, [rbp-8]\n'
           '    取帧64 r0, [rbp-8]\n'
           '    返回\n')
    src = os.path.join(w, 'rl1.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(RL1)
    o = os.path.join(w, 'rl1.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    act = active_text(o)
    if rc != 0 or not c or c['rl'] != 1 or act.count('取帧64 r0, [rbp-8]') != 1:
        bad.append('重取消冗 正例(同寄): rc=%d cnt=%s act=%r' % (rc, c, act))
    o_off = os.path.join(w, 'rl1.norl.asm')
    rc2, out2 = run([opt, src, '-o', o_off, '--peep-only', '--no-rl'])
    c2 = counts(out2)
    o_base = os.path.join(w, 'rl1.base.asm')
    rc_b, out_b = run([opt, src, '-o', o_base, '--peep-only'] + ALLNO)
    c_b = counts(out_b)
    if rc2 != 0 or not c2 or c2['rl'] != 0 or active_text(o_off).count('取帧64 r0, [rbp-8]') != 2:
        bad.append('重取消冗: --no-rl 隔离失败 rc=%d cnt=%s' % (rc2, c2))
    if rc_b != 0 or not c_b or any(c_b.values()) or sha(o_off) != sha(o_base):
        bad.append('重取消冗: --no-rl 输出 != 全关基线 cnt=%s' % c_b)
    print('重取消冗(同寄) 全开=%s 关rl=%s' % (c, c2))

    RL2 = ('_入口:\n'
           '    取帧64 r0, [rbp-8]\n'
           '    取帧64 r1, [rbp-8]\n'
           '    移64 r0, r1\n'
           '    返回\n')
    src = os.path.join(w, 'rl2.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(RL2)
    o = os.path.join(w, 'rl2.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    act = active_text(o)
    if rc != 0 or not c or c['rl'] != 1 or act.count('取帧64') != 1 or '移64 r1, r0' not in act:
        bad.append('重取消冗 正例(异寄换移): rc=%d cnt=%s act=%r' % (rc, c, act))
    print('重取消冗(异寄) 全开=%s' % c)

    RL_NEGS = [
        ('存帧同址失效',
         '_入口:\n    取帧64 r0, [rbp-8]\n    存帧64 [rbp-8], r1\n    取帧64 r0, [rbp-8]\n    返回\n'),
        ('存帧重叠失效',
         '_入口:\n    取帧64 r0, [rbp-8]\n    存帧32 [rbp-10], r1\n    取帧64 r0, [rbp-8]\n    返回\n'),
        ('不同宽不折',
         '_入口:\n    取帧64 r0, [rbp-8]\n    取帧32 r0, [rbp-8]\n    返回\n'),
        ('持有者被写失效',
         '_入口:\n    取帧64 r0, [rbp-8]\n    移动 r0, 1000\n    取帧64 r0, [rbp-8]\n    返回\n'),
        ('调用清表',
         '_入口:\n    取帧64 r0, [rbp-8]\n    调用 .Lf\n    取帧64 r0, [rbp-8]\n    返回\n.Lf:\n    返回\n'),
        ('标号清表',
         '_入口:\n    取帧64 r0, [rbp-8]\n    跳转 .Lg\n.Lg:\n    取帧64 r0, [rbp-8]\n    返回\n'),
    ]
    for nm, body in RL_NEGS:
        src = os.path.join(w, 'rln.asm')
        io.open(src, 'w', encoding='utf-8', newline='\n').write(body)
        o = os.path.join(w, 'rln.asm.out')
        rc, out = run([opt, src, '-o', o, '--peep-only'])
        c = counts(out)
        if rc != 0 or not c or c['rl'] != 0:
            bad.append('重取消冗 负例(%s): rc=%d cnt=%s' % (nm, rc, c))
        ra, _ = run([ASM, o, '-o', os.path.join(w, 'rln.exe')])
        if ra != 0:
            bad.append('重取消冗 负例(%s): asm_zh 失败 rc=%d' % (nm, ra))
    print('重取消冗负例 6 项 rl=0')

    # ===== Gate 6.4：重复 64 位复制消除（dc）专项 =====
    DC1 = ('_入口:\n'
           '    移64 r2, r3\n'
           '    移动 r0, 1000\n'
           '    移64 r2, r3\n'
           '    返回\n')
    src = os.path.join(w, 'dc1.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(DC1)
    o = os.path.join(w, 'dc1.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    act = active_text(o)
    if rc != 0 or not c or c['dc'] != 1 or act.count('移64 r2, r3') != 1:
        bad.append('复移消 正例: rc=%d cnt=%s act=%r' % (rc, c, act))
    o_off = os.path.join(w, 'dc1.nodc.asm')
    rc2, out2 = run([opt, src, '-o', o_off, '--peep-only', '--no-dc'])
    c2 = counts(out2)
    o_base = os.path.join(w, 'dc1.base.asm')
    rc_b, out_b = run([opt, src, '-o', o_base, '--peep-only'] + ALLNO)
    c_b = counts(out_b)
    if rc2 != 0 or not c2 or c2['dc'] != 0 or active_text(o_off).count('移64 r2, r3') != 2:
        bad.append('复移消: --no-dc 隔离失败 rc=%d cnt=%s' % (rc2, c2))
    if rc_b != 0 or not c_b or any(c_b.values()) or sha(o_off) != sha(o_base):
        bad.append('复移消: --no-dc 输出 != 全关基线 cnt=%s' % c_b)
    print('复移消(重复移) 全开=%s 关dc=%s' % (c, c2))

    DC2 = ('_入口:\n'
           '    移64 r2, r2\n'
           '    返回\n')
    src = os.path.join(w, 'dc2.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(DC2)
    o = os.path.join(w, 'dc2.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    act = active_text(o)
    if rc != 0 or not c or c['dc'] != 1 or '移64 r2, r2' in act:
        bad.append('复移消 自移: rc=%d cnt=%s act=%r' % (rc, c, act))

    DC_NEGS = [
        ('源被写失效',
         '_入口:\n    移64 r2, r3\n    移64 r3, r0\n    移64 r2, r3\n    返回\n'),
        ('目的被写失效',
         '_入口:\n    移64 r2, r3\n    移动 r2, 1000\n    移64 r2, r3\n    返回\n'),
        ('32位移清拷贝',
         '_入口:\n    移64 r2, r3\n    移32 r2, r3\n    移64 r2, r3\n    返回\n'),
        ('rsp变清拷贝',
         '_入口:\n    移64 r6, r4\n    减栈 8\n    移64 r6, r4\n    返回\n'),
        ('调用清副本',
         '_入口:\n    移64 r2, r3\n    移动 r0, 1000\n    调用 .Lf\n    移64 r2, r3\n    返回\n.Lf:\n    返回\n'),
    ]
    for nm, body in DC_NEGS:
        src = os.path.join(w, 'dcn.asm')
        io.open(src, 'w', encoding='utf-8', newline='\n').write(body)
        o = os.path.join(w, 'dcn.asm.out')
        rc, out = run([opt, src, '-o', o, '--peep-only'])
        c = counts(out)
        if rc != 0 or not c or c['dc'] != 0:
            bad.append('复移消 负例(%s): rc=%d cnt=%s' % (nm, rc, c))
        ra, _ = run([ASM, o, '-o', os.path.join(w, 'dcn.exe')])
        if ra != 0:
            bad.append('复移消 负例(%s): asm_zh 失败 rc=%d' % (nm, ra))
    print('复移消负例 5 项 dc=0')

    # ===== Gate 6.5：窥环提（lp）专项 =====
    LP_BODY = ('_入口:\n'
               '    取帧64 r0, [rbp-8]\n'
               '    移动 r0, 0\n'
               '    存帧64 [rbp-8], r0\n'
               '.Lloop:\n'
               '    取帧64 r0, [rbp-8]\n'
               '    加64 r0, 1\n'
               '    存帧64 [rbp-8], r0\n'
               '    比较64 r0, 10\n'
               '    小跳 .Lloop\n'
               '    返回\n')
    src = os.path.join(w, 'lp.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(LP_BODY)
    o = os.path.join(w, 'lp.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    act = active_text(o)
    if rc != 0 or not c or c['lp'] != 1:
        bad.append('窥环提: 全开计数异常 rc=%d cnt=%s' % (rc, c))
    for s in ('取帧64 r8, [rbp-8]', '移64 r0, r8', '移64 r8, r0', '存帧64 [rbp-8], r8'):
        if s not in act:
            bad.append('窥环提: 缺期望输出 %r' % s)
    o_off = os.path.join(w, 'lp.nolp.asm')
    rc, out = run([opt, src, '-o', o_off, '--peep-only', '--no-lp'])
    c2 = counts(out)
    act2 = active_text(o_off)
    if rc != 0 or not c2 or c2['lp'] != 0 or '取帧64 r8' in act2:
        bad.append('窥环提: --no-lp 隔离失败 rc=%d cnt=%s' % (rc, c2))
    rexe = os.path.join(w, 'lp.exe')
    ra, _ = run([ASM, o, '-o', rexe])
    if ra != 0:
        bad.append('窥环提: asm_zh 汇编失败 rc=%d' % ra)
    print('窥环提 全开=%s 关lp=%s' % (c, c2))

    LP_NEGS = [
        ('环内调用拒',
         '_入口:\n    移动 r0, 0\n    存帧64 [rbp-8], r0\n.Lloop:\n    取帧64 r0, [rbp-8]\n    调用 .Lf\n    存帧64 [rbp-8], r0\n    比较64 r0, 10\n    小跳 .Lloop\n    返回\n.Lf:\n    返回\n'),
        ('取帧址泄漏拒',
         '_入口:\n    取帧址 r1, [rbp-8]\n    移动 r0, 0\n    存帧64 [rbp-8], r0\n.Lloop:\n    取帧64 r0, [rbp-8]\n    加64 r0, 1\n    存帧64 [rbp-8], r0\n    比较64 r0, 10\n    小跳 .Lloop\n    返回\n'),
        ('三寄存器占用拒',
         '_入口:\n    移动 r0, 0\n    存帧64 [rbp-8], r0\n.Lloop:\n    取帧64 r0, [rbp-8]\n    移64 r8, r0\n    移64 r9, r0\n    移64 r10, r0\n    存帧64 [rbp-8], r0\n    比较64 r0, 10\n    小跳 .Lloop\n    返回\n'),
    ]
    for nm, body in LP_NEGS:
        src = os.path.join(w, 'lpn.asm')
        io.open(src, 'w', encoding='utf-8', newline='\n').write(body)
        o = os.path.join(w, 'lpn.asm.out')
        rc, out = run([opt, src, '-o', o, '--peep-only'])
        c = counts(out)
        if rc != 0 or not c or c['lp'] != 0:
            bad.append('窥环提 负例(%s): rc=%d cnt=%s' % (nm, rc, c))
    print('窥环提负例 3 项 lp=0')

    # Gate 6.8: 窥环提 只读槽（存数=0）只插头前载入、不做出口回写
    LP_RO = ('_入口:\n'
             '    取帧64 r0, [rbp-8]\n'
             '    存帧64 [rbp-16], r0\n'
             '    移动 r0, 0\n'
             '    存帧64 [rbp-8], r0\n'
             '.Lloop:\n'
             '    取帧64 r0, [rbp-16]\n'
             '    加64 r0, 1\n'
             '    存帧64 [rbp-24], r0\n'
             '    取帧64 r1, [rbp-16]\n'
             '    比较64 r1, 10\n'
             '    小跳 .Lloop\n'
             '    返回\n')
    src = os.path.join(w, 'lpro.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(LP_RO)
    o = os.path.join(w, 'lpro.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    act = active_text(o)
    if rc != 0 or not c or c['lp'] != 1:
        bad.append('窥环提 只读槽: 全开计数异常 rc=%d cnt=%s' % (rc, c))
    for s in ('取帧64 r8, [rbp-16]', '移64 r0, r8', '比较64 r8, 10'):
        if s not in act:
            bad.append('窥环提 只读槽: 缺期望输出 %r' % s)
    if '存帧64 [rbp-16], r8' in act:
        bad.append('窥环提 只读槽: 不应有出口回写 act=%r' % act)
    rexe = os.path.join(w, 'lpro.exe')
    ra, _ = run([ASM, o, '-o', rexe])
    if ra != 0:
        bad.append('窥环提 只读槽: asm_zh 汇编失败 rc=%d' % ra)
    print('窥环提 只读槽不回写 全开=%s' % c)

    # ===== Gate 6.6：尾调用优化（tc）专项 =====
    TC_G = ('; === g ===\n'
            'g:\n'
            '    压栈 r5\n    压栈 r3\n    移64 r5, r4\n    减栈 32\n'
            '    存帧32 [rbp-24], r1\n    取帧32 r0, [rbp-24]\n'
            '    加栈 32\n    弹栈 r3\n    弹栈 r5\n    返回\n')
    TC_BODY = ('; === _入口 ===\n'
               '_入口:\n'
               '    压栈 r5\n    压栈 r3\n    移64 r5, r4\n    减栈 64\n'
               '    取帧32 r0, [rbp-24]\n    压栈 r0\n    减栈 40\n'
               '    取栈64 r0, [rsp+40]\n    移64 r1, r0\n'
               '    调用 .L1\n    加栈 48\n    跳转 .Lepi\n'
               '.Lepi:\n    加栈 64\n    弹栈 r3\n    弹栈 r5\n    返回\n'
               '.L1:\n' + TC_G)
    src = os.path.join(w, 'tc.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(TC_BODY)
    o = os.path.join(w, 'tc.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    act = active_text(o)
    if rc != 0 or not c or c['tc'] != 1:
        bad.append('尾调: 全开计数异常 rc=%d cnt=%s' % (rc, c))
    if '调用 .L1' in act or '加栈 112' not in act or '加栈 64' not in act or '加栈 48' in act or '跳转 .L1' not in act:
        bad.append('尾调: 期望替换缺失(加栈 48+64 应合并为 112) act=%r' % act)
    if '跳转 .Lepi' in act:
        bad.append('尾调: 旧 跳转 .Lepi 未删 act=%r' % act)
    o_off = os.path.join(w, 'tc.notc.asm')
    rc, out = run([opt, src, '-o', o_off, '--peep-only', '--no-tc'])
    c2 = counts(out)
    act2 = active_text(o_off)
    if rc != 0 or not c2 or c2['tc'] != 0 or '调用 .L1' not in act2:
        bad.append('尾调: --no-tc 隔离失败 rc=%d cnt=%s' % (rc, c2))
    rexe = os.path.join(w, 'tc.exe')
    ra, _ = run([ASM, o, '-o', rexe])
    if ra != 0:
        bad.append('尾调: asm_zh 汇编失败 rc=%d' % ra)
    print('尾调 全开=%s 关tc=%s' % (c, c2))
    TC_NEGS = [
        ('epilogue弹栈不对称',
         TC_BODY.replace('.Lepi:\n    加栈 64\n    弹栈 r3\n    弹栈 r5\n    返回\n',
                         '.Lepi:\n    加栈 64\n    弹栈 r5\n    弹栈 r3\n    返回\n')),
        ('callee非函数入口',
         TC_BODY.replace('调用 .L1', '调用 .Llepi2').replace('.L1:\n', '.Llepi2:\n    跳转 .L1\n.L1:\n')),
        ('callee栈参数拒',
         TC_BODY.replace('    存帧32 [rbp-24], r1\n', '    存帧32 [rbp-24], r1\n    取帧32 r0, [rbp+16]\n')),
    ]
    for nm, body in TC_NEGS:
        src = os.path.join(w, 'tcn.asm')
        io.open(src, 'w', encoding='utf-8', newline='\n').write(body)
        o = os.path.join(w, 'tcn.asm.out')
        rc, out = run([opt, src, '-o', o, '--peep-only'])
        c = counts(out)
        if rc != 0 or not c or c['tc'] != 0:
            bad.append('尾调 负例(%s): rc=%d cnt=%s' % (nm, rc, c))
    print('尾调负例 3 项 tc=0')

    # ===== Gate 6.7：常数乘/左移强度削减（sr）专项 =====
    SR1 = ('_入口:\n'
           '    移动 r0, 8\n'
           '    乘 r3, r0\n'
           '    移32 r0, r3\n'
           '    返回\n')
    src = os.path.join(w, 'sr1.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(SR1)
    o = os.path.join(w, 'sr1.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    act = active_text(o)
    if rc != 0 or not c or c['sr'] != 1 or '左移 r3, 3' not in act or '乘 r3, r0' in act:
        bad.append('移乘折 正例①(乘2^p): rc=%d cnt=%s act=%r' % (rc, c, act))
    o_off = os.path.join(w, 'sr1.nosr.asm')
    rc, out = run([opt, src, '-o', o_off, '--peep-only', '--no-sr'])
    c2 = counts(out)
    act2 = active_text(o_off)
    if rc != 0 or not c2 or c2['sr'] != 0 or '乘 r3, r0' not in act2:
        bad.append('移乘折: --no-sr 隔离失败 rc=%d cnt=%s' % (rc, c2))
    rexe = os.path.join(w, 'sr1.exe')
    ra, _ = run([ASM, o, '-o', rexe])
    if ra != 0:
        bad.append('移乘折: asm_zh 汇编失败 rc=%d' % ra)
    print('移乘折① 全开=%s 关sr=%s' % (c, c2))

    SR2 = ('_入口:\n'
           '    移动 r0, 5\n'
           '    移32 r1, r0\n'
           '    左移 r3, cl\n'
           '    移32 r0, r3\n'
           '    返回\n')
    src = os.path.join(w, 'sr2.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(SR2)
    o = os.path.join(w, 'sr2.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    act = active_text(o)
    if rc != 0 or not c or c['sr'] != 1 or '左移 r3, 5' not in act or '左移 r3, cl' in act:
        bad.append('移乘折 正例②(左移imm): rc=%d cnt=%s act=%r' % (rc, c, act))
    rexe = os.path.join(w, 'sr2.exe')
    ra, _ = run([ASM, o, '-o', rexe])
    if ra != 0:
        bad.append('移乘折②: asm_zh 汇编失败 rc=%d' % ra)
    print('移乘折② 全开=%s' % c)

    SR_NEGS = [
        ('非2幂不折',
         '_入口:\n    移动 r0, 3\n    乘 r3, r0\n    移32 r0, r3\n    返回\n'),
        ('r0活不折',
         '_入口:\n    移动 r0, 8\n    乘 r3, r0\n    加64 r2, r0\n    返回\n'),
        ('移位量超255不折',
         '_入口:\n    移动 r0, 300\n    移32 r1, r0\n    左移 r3, cl\n    移32 r0, r3\n    返回\n'),
    ]
    for nm, body in SR_NEGS:
        src = os.path.join(w, 'srn.asm')
        io.open(src, 'w', encoding='utf-8', newline='\n').write(body)
        o = os.path.join(w, 'srn.asm.out')
        rc, out = run([opt, src, '-o', o, '--peep-only'])
        c = counts(out)
        if rc != 0 or not c or c['sr'] != 0:
            bad.append('移乘折 负例(%s): rc=%d cnt=%s' % (nm, rc, c))
    print('移乘折负例 3 项 sr=0')
    # ===== Gate 6.43：移乘折 ③ 移32 层（类28 同 --no-sr）=====
    SR3 = ('_入口:\n'
           '    移32 r3, r0\n'
           '    移动 r0, 256\n'
           '    移32 r9, r0\n'
           '    乘 r3, r9\n'
           '    取帧64 r0, [rbp-8]\n'
           '    返回\n')
    src = os.path.join(w, 'sr3.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(SR3)
    o = os.path.join(w, 'sr3.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    act = active_text(o)
    if (rc != 0 or not c or c['sr'] != 1 or '左移 r3, 8' not in act
            or '乘 r3, r9' in act or '移32 r9, r0' in act):
        bad.append('移乘折 ③(移32 层 乘 2^p): rc=%d cnt=%s act=%r' % (rc, c, act))
    ra, _ = run([ASM, o, '-o', os.path.join(w, 'sr3.exe')])
    if ra != 0:
        bad.append('移乘折 ③: asm_zh 汇编失败 rc=%d' % ra)
    o_off = os.path.join(w, 'sr3.nosr.asm')
    rc_off, out_off = run([opt, src, '-o', o_off, '--peep-only', '--no-sr'])
    c2 = counts(out_off)
    act2 = active_text(o_off)
    if rc_off != 0 or not c2 or c2['sr'] != 0 or '乘 r3, r9' not in act2 or '移32 r9, r0' not in act2:
        bad.append('移乘折 ③: --no-sr 隔离失败 rc=%d cnt=%s act=%r' % (rc_off, c2, act2))
    print('移乘折 ③(移32 层) 全开=%s 关sr=%s' % (c, c2))
    SR3N = ('_入口:\n'
            '    移32 r3, r0\n'
            '    移动 r0, 72\n'
            '    移32 r9, r0\n'
            '    乘 r3, r9\n'
            '    取帧64 r0, [rbp-8]\n'
            '    返回\n')
    src = os.path.join(w, 'sr3n.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(SR3N)
    o = os.path.join(w, 'sr3n.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    if rc != 0 or not c or c['sr'] != 0:
        bad.append('移乘折 ③ 负例(非 2^p): rc=%d cnt=%s' % (rc, c))
    ra, _ = run([ASM, o, '-o', os.path.join(w, 'sr3n.exe')])
    if ra != 0:
        bad.append('移乘折 ③ 负例: asm_zh 失败 rc=%d' % ra)
    print('移乘折 ③ 负例 1 项 sr=0')

    # ===== Gate 6.8：移动/移即 r0,K(非负) 紧邻 符号扩展 r0,r0 恒等删（类20）=====
    SX0 = ('_入口:\n'
           '    移动 r0, 5\n'
           '    符号扩展 r0, r0\n'
           '    返回\n')
    src = os.path.join(w, 'sx0.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(SX0)
    o = os.path.join(w, 'sx0.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    act = active_text(o)
    if rc != 0 or not c or c['sx'] != 1 or '符号扩展 r0, r0' in act:
        bad.append('符号扩展恒等(r0 常量): rc=%d cnt=%s act=%r' % (rc, c, act))
    o_off = os.path.join(w, 'sx0.nosx.asm')
    rc, out = run([opt, src, '-o', o_off, '--peep-only', '--no-sx'])
    c2 = counts(out)
    act2 = active_text(o_off)
    if rc != 0 or not c2 or c2['sx'] != 0 or '符号扩展 r0, r0' not in act2:
        bad.append('符号扩展恒等: --no-sx 隔离失败 rc=%d cnt=%s' % (rc, c2))
    print('符号扩展恒等 全开=%s 关sx=%s' % (c, c2))

    SX0_NEG = ('_入口:\n'
               '    移动 r0, -5\n'
               '    符号扩展 r0, r0\n'
               '    返回\n')
    src = os.path.join(w, 'sx0n.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(SX0_NEG)
    o = os.path.join(w, 'sx0n.asm.out')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    act = active_text(o)
    if rc != 0 or not c or c['sx'] != 0 or '符号扩展 r0, r0' not in act:
        bad.append('符号扩展恒等 负例(负立即数): rc=%d cnt=%s act=%r' % (rc, c, act))
    print('符号扩展恒等负例 tc/sx=0')

    # ===== Gate 6.9：寄存器复制折叠（cf）专项 =====
    CF_A = ('_入口:\n'
            '    移64 r0, r8\n'
            '    比较64 r0, 10\n'
            '    移动 r0, 0\n'
            '    返回\n')
    src = os.path.join(w, 'cfa.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(CF_A)
    o = os.path.join(w, 'cfa.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    act = active_text(o)
    if rc != 0 or not c or c['cf'] != 1 or '比较64 r8, 10' not in act or '移64 r0, r8' in act:
        bad.append('复移折 A: rc=%d cnt=%s act=%r' % (rc, c, act))
    o_off = os.path.join(w, 'cfa.nocf.asm')
    rc, out = run([opt, src, '-o', o_off, '--peep-only', '--no-cf'])
    c2 = counts(out)
    act2 = active_text(o_off)
    if rc != 0 or not c2 or c2['cf'] != 0 or '移64 r0, r8' not in act2 or '比较64 r0, 10' not in act2:
        bad.append('复移折 A: --no-cf 隔离失败 rc=%d cnt=%s' % (rc, c2))
    rexe = os.path.join(w, 'cfa.exe')
    ra, _ = run([ASM, o, '-o', rexe])
    if ra != 0:
        bad.append('复移折 A: asm_zh 汇编失败 rc=%d' % ra)
    print('复移折 A 全开=%s 关cf=%s' % (c, c2))

    CF_B = ('_入口:\n'
            '    移64 r0, r8\n'
            '    加64 r0, 1\n'
            '    移64 r8, r0\n'
            '    加64 r2, r8\n'
            '    移动 r0, 0\n'
            '    返回\n')
    src = os.path.join(w, 'cfb.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(CF_B)
    o = os.path.join(w, 'cfb.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    act = active_text(o)
    if rc != 0 or not c or c['cf'] != 1 or '加64 r8, 1' not in act or '移64 r0, r8' in act or '移64 r8, r0' in act:
        bad.append('复移折 B: rc=%d cnt=%s act=%r' % (rc, c, act))
    rexe = os.path.join(w, 'cfb.exe')
    ra, _ = run([ASM, o, '-o', rexe])
    if ra != 0:
        bad.append('复移折 B: asm_zh 汇编失败 rc=%d' % ra)
    o_off = os.path.join(w, 'cfb.nocf.asm')
    rc, out = run([opt, src, '-o', o_off, '--peep-only', '--no-cf'])
    c2 = counts(out)
    act2 = active_text(o_off)
    if rc != 0 or not c2 or c2['cf'] != 0 or '移64 r8, r0' not in act2:
        bad.append('复移折 B: --no-cf 隔离失败 rc=%d cnt=%s' % (rc, c2))
    print('复移折 B 全开=%s' % c)

    CF_NEGS = [
        ('rD活不折',
         '_入口:\n    移64 r0, r8\n    比较64 r0, 10\n    加64 r2, r0\n    返回\n'),
        ('X含rD不折',
         '_入口:\n    移64 r0, r8\n    加64 r0, r0\n    移64 r8, r0\n    加64 r2, r8\n    移动 r0, 0\n    返回\n'),
        ('中段普通指令清窗',
         '_入口:\n    移64 r0, r8\n    加64 r3, 1\n    比较64 r0, 10\n    移动 r0, 0\n    返回\n'),
        ('移32不折',
         '_入口:\n    移32 r0, r8\n    比较32 r0, 10\n    移动 r0, 0\n    返回\n'),
    ]
    for nm, body in CF_NEGS:
        src = os.path.join(w, 'cfn.asm')
        io.open(src, 'w', encoding='utf-8', newline='\n').write(body)
        o = os.path.join(w, 'cfn.asm.out')
        rc, out = run([opt, src, '-o', o, '--peep-only'])
        c = counts(out)
        if rc != 0 or not c or c['cf'] != 0:
            bad.append('复移折 负例(%s): rc=%d cnt=%s' % (nm, rc, c))
    print('复移折负例 4 项 cf=0')

    # Gate 6.11: C（冗余回移删）/ E（rD,rS 皆死 单 op 折）
    CF_E = ('_入口:\n'
            '    移64 r0, r8\n'
            '    加64 r0, 1\n'
            '    移动 r0, 0\n'
            '    返回\n')
    src = os.path.join(w, 'cfe.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(CF_E)
    o = os.path.join(w, 'cfe.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    act = active_text(o)
    if rc != 0 or not c or c['cf'] != 1 or '加64 r8, 1' not in act or '移64 r0, r8' in act or '加64 r0, 1' in act:
        bad.append('复移折 E: rc=%d cnt=%s act=%r' % (rc, c, act))
    rexe = os.path.join(w, 'cfe.exe')
    ra, _ = run([ASM, o, '-o', rexe])
    if ra != 0:
        bad.append('复移折 E: asm_zh 汇编失败 rc=%d' % ra)
    print('复移折 E 全开=%s' % c)

    CF_C = ('_入口:\n'
            '    移64 r0, r8\n'
            '    移64 r8, r0\n'
            '    加64 r2, r8\n'
            '    移动 r0, 0\n'
            '    返回\n')
    src = os.path.join(w, 'cfc.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(CF_C)
    o = os.path.join(w, 'cfc.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    act = active_text(o)
    if rc != 0 or not c or c['cf'] != 1 or '移64 r0, r8' not in act or '移64 r8, r0' in act or '加64 r2, r8' not in act:
        bad.append('复移折 C: rc=%d cnt=%s act=%r' % (rc, c, act))
    rexe = os.path.join(w, 'cfc.exe')
    ra, _ = run([ASM, o, '-o', rexe])
    if ra != 0:
        bad.append('复移折 C: asm_zh 汇编失败 rc=%d' % ra)
    print('复移折 C 全开=%s' % c)

    CF_CE_NEGS = [
        ('E rS活不折',
         '_入口:\n    移64 r0, r8\n    加64 r0, 1\n    加64 r2, r8\n    移动 r0, 0\n    返回\n'),
        ('C 方向不符不折',
         '_入口:\n    移64 r0, r8\n    移64 r3, r0\n    加64 r2, r8\n    移动 r0, 0\n    返回\n'),
    ]
    for nm, body in CF_CE_NEGS:
        src = os.path.join(w, 'cfce.asm')
        io.open(src, 'w', encoding='utf-8', newline='\n').write(body)
        o = os.path.join(w, 'cfce.asm.out')
        rc, out = run([opt, src, '-o', o, '--peep-only'])
        c = counts(out)
        if rc != 0 or not c or c['cf'] != 0:
            bad.append('复移折 C/E 负例(%s): rc=%d cnt=%s' % (nm, rc, c))
    print('复移折 C/E 负例 2 项 cf=0')

    # ===== Gate 6.13：压弹累折（pa，--no-pa）专项 =====
    TAIL_PA = '    加64 r2, r8\n    移动 r0, 1000\n    返回\n'
    PA1 = ('_入口:\n'
           '    移64 r0, r8\n'
           '    压栈 r0\n'
           '    移64 r0, r9\n'
           '    与64 r0, 7\n'
           '    移64 r3, r0\n'
           '    弹栈 r0\n'
           '    加64 r0, r3\n'
           '    移64 r8, r0\n' + TAIL_PA)
    PA2 = ('_入口:\n'
           '    移64 r0, r8\n'
           '    减栈 8\n'
           '    存栈64 [rsp+0], r0\n'
           '    移64 r0, r9\n'
           '    与64 r0, 7\n'
           '    移64 r3, r0\n'
           '    取栈64 r0, [rsp+0]\n'
           '    加栈 8\n'
           '    加64 r0, r3\n'
           '    移64 r8, r0\n' + TAIL_PA)
    for nm, body in (('PA1(压栈/弹栈)', PA1), ('PA2(减栈对/取栈对)', PA2)):
        src = os.path.join(w, 'pa.asm')
        io.open(src, 'w', encoding='utf-8', newline='\n').write(body)
        o = os.path.join(w, 'pa.all.asm')
        rc, out = run([opt, src, '-o', o, '--peep-only'])
        c = counts(out)
        act = active_text(o)
        if rc != 0 or not c or c['pa'] != 1 or '加64 r8, r3' not in act or '移64 r8, r0' in act or '压栈 r0' in act or '弹栈 r0' in act or '加64 r0, r3' in act:
            bad.append('压弹累折 %s: rc=%d cnt=%s act=%r' % (nm, rc, c, act))
        rexe = os.path.join(w, 'pa.exe')
        ra, _ = run([ASM, o, '-o', rexe])
        if ra != 0:
            bad.append('压弹累折 %s: asm_zh 汇编失败 rc=%d' % (nm, ra))
        o_off = os.path.join(w, 'pa.nopa.asm')
        rc_off, out_off = run([opt, src, '-o', o_off, '--peep-only', '--no-pa'])
        c2 = counts(out_off)
        act2 = active_text(o_off)
        if rc_off != 0 or not c2 or c2['pa'] != 0 or '压栈 r0' not in act2 or '移64 r8, r0' not in act2:
            bad.append('压弹累折 %s: --no-pa 隔离失败 rc=%d cnt=%s' % (nm, rc_off, c2))
        print('压弹累折 %s 全开=%s 关pa=%s' % (nm, c, c2))
    PA_NEGS = [
        ('BODY 含 rS', '_入口:\n    移64 r0, r8\n    压栈 r0\n    加64 r8, 1\n    弹栈 r0\n    加64 r0, r3\n    移64 r8, r0\n' + TAIL_PA),
        ('rD 活不折', '_入口:\n    移64 r0, r8\n    压栈 r0\n    移64 r0, r9\n    与64 r0, 7\n    移64 r3, r0\n    弹栈 r0\n    加64 r0, r3\n    移64 r8, r0\n    加64 r2, r0\n    返回\n'),
        ('X 含 rD 不折', '_入口:\n    移64 r0, r8\n    压栈 r0\n    移64 r0, r9\n    与64 r0, 7\n    移64 r3, r0\n    弹栈 r0\n    加64 r0, r0\n    移64 r8, r0\n' + TAIL_PA),
        ('BODY 有跳转', '_入口:\n    移64 r0, r8\n    压栈 r0\n    跳转 .Lx\n    弹栈 r0\n    加64 r0, r3\n    移64 r8, r0\n    加64 r2, r8\n    移动 r0, 0\n.Lx:\n    返回\n'),
        ('BODY 先读 rD', '_入口:\n    移64 r0, r8\n    压栈 r0\n    加64 r2, r0\n    弹栈 r0\n    加64 r0, r3\n    移64 r8, r0\n' + TAIL_PA),
        ('D 非算术', '_入口:\n    移64 r0, r8\n    压栈 r0\n    移64 r0, r9\n    与64 r0, 7\n    移64 r3, r0\n    弹栈 r0\n    比较64 r0, r3\n    移64 r8, r0\n' + TAIL_PA),
    ]
    for nm, body in PA_NEGS:
        src = os.path.join(w, 'pan.asm')
        io.open(src, 'w', encoding='utf-8', newline='\n').write(body)
        o = os.path.join(w, 'pan.asm.out')
        rc, out = run([opt, src, '-o', o, '--peep-only'])
        c = counts(out)
        if rc != 0 or not c or c['pa'] != 0:
            bad.append('压弹累折 负例(%s): rc=%d cnt=%s' % (nm, rc, c))
    print('压弹累折负例 6 项 pa=0')

    # ===== Gate 6.14：长移折（lf，--no-lf）专项 =====
    WIN_LF = ('    减栈 8\n    存栈64 [rsp+0], r0\n    移动 r0, 7\n    符号扩展 r0, r0\n'
              '    移64 r3, r0\n    取栈64 r0, [rsp+0]\n    加栈 8\n    与64 r0, r3\n')
    LF1 = '_入口:\n    移64 r0, r8\n' + WIN_LF + '    移64 r2, r0\n    加64 r2, r8\n    移动 r0, 1000\n    返回\n'
    LF2 = ('_入口:\n    移动 r1, 7\n    移64 r0, r8\n    加64 r0, r1\n    移64 r2, r0\n'
           '    加64 r2, r8\n    移动 r0, 1000\n    返回\n')
    for nm, body, must, forbid in (
        ('LF1(长算折窗)', LF1, ('移64 r2, r8', '与64 r2, 7'),
         ('移64 r0, r8', '移64 r2, r0', '与64 r0, 7')),
        ('LF2(中文单行)', LF2, ('移64 r2, r8', '加64 r2, 7'),
         ('移64 r0, r8', '移64 r2, r0', '加64 r0, 7'))):
        src = os.path.join(w, 'lf.asm')
        io.open(src, 'w', encoding='utf-8', newline='\n').write(body)
        o = os.path.join(w, 'lf.all.asm')
        rc, out = run([opt, src, '-o', o, '--peep-only'])
        c = counts(out)
        act = active_text(o)
        if rc != 0 or not c or c['lf'] != 1:
            bad.append('长移折 %s: rc=%d cnt=%s' % (nm, rc, c))
        for s in must:
            if s not in act:
                bad.append('长移折 %s: 缺期望输出 %r act=%r' % (nm, s, act))
        for s in forbid:
            if s in act:
                bad.append('长移折 %s: 出现禁止输出 %r' % (nm, s))
        rexe = os.path.join(w, 'lf.exe')
        ra, _ = run([ASM, o, '-o', rexe])
        if ra != 0:
            bad.append('长移折 %s: asm_zh 汇编失败 rc=%d' % (nm, ra))
        o_off = os.path.join(w, 'lf.nolf.asm')
        rc_off, out_off = run([opt, src, '-o', o_off, '--peep-only', '--no-lf'])
        c2 = counts(out_off)
        act2 = active_text(o_off)
        if rc_off != 0 or not c2 or c2['lf'] != 0 or '移64 r2, r0' not in act2:
            bad.append('长移折 %s: --no-lf 隔离失败 rc=%d cnt=%s' % (nm, rc_off, c2))
        print('长移折 %s 全开=%s 关lf=%s' % (nm, c, c2))
    LF_NEGS = [
        ('rD 活不折', '_入口:\n    移64 r0, r8\n' + WIN_LF + '    移64 r2, r0\n    加64 r2, r8\n    加64 r2, r0\n    移动 r0, 1000\n    返回\n'),
        ('rT==rS 不折', '_入口:\n    移64 r0, r8\n' + WIN_LF + '    移64 r8, r0\n    加64 r2, r8\n    移动 r0, 1000\n    返回\n'),
        ('B 比较不折', '_入口:\n    移64 r0, r8\n    减栈 8\n    存栈64 [rsp+0], r0\n    移动 r0, 7\n    符号扩展 r0, r0\n'
                       '    移64 r3, r0\n    取栈64 r0, [rsp+0]\n    加栈 8\n    比较64 r0, r3\n    移64 r2, r0\n    加64 r2, r8\n    移动 r0, 1000\n    返回\n'),
        ('X 含 rT 不折', '_入口:\n    移64 r0, r8\n    加64 r0, r2\n    移64 r2, r0\n    加64 r2, r8\n    移动 r0, 1000\n    返回\n'),
    ]
    for nm, body in LF_NEGS:
        src = os.path.join(w, 'lfn.asm')
        io.open(src, 'w', encoding='utf-8', newline='\n').write(body)
        o = os.path.join(w, 'lfn.asm.out')
        rc, out = run([opt, src, '-o', o, '--peep-only'])
        c = counts(out)
        if rc != 0 or not c or c['lf'] != 0:
            bad.append('长移折 负例(%s): rc=%d cnt=%s' % (nm, rc, c))
    print('长移折负例 4 项 lf=0')

    # ===== Gate 6.15：循环旋转（ro，--no-ro）专项 =====
    RO1 = ('_入口:\n'
           '    移动 r8, 0\n'
           '.Lh:\n'
           '    比较64 r8, 10\n'
           '    大于等跳 .Lout\n'
           '    加64 r9, 1\n'
           '    加64 r8, 1\n'
           '    跳转 .Lh\n'
           '.Lout:\n'
           '    移动 r0, r9\n'
           '    返回\n')
    RO2 = ('_入口:\n'
           '.Lh2:\n'
           '    比较64 r8, 10\n'
           '    小于等跳 .Lout2\n'
           '    加64 r8, 1\n'
           '    跳转 .Lh2\n'
           '.Lout2:\n'
           '    移动 r0, 8\n'
           '    返回\n')
    for nm, body, want_inv in (('RO1(大于等跳→小跳)', RO1, '小跳 .L'), ('RO2(小于等跳→大跳)', RO2, '大跳 .L')):
        src = os.path.join(w, 'ro.asm')
        io.open(src, 'w', encoding='utf-8', newline='\n').write(body)
        o = os.path.join(w, 'ro.all.asm')
        rc, out = run([opt, src, '-o', o, '--peep-only'])
        c = counts(out)
        act = active_text(o)
        cmp_inv = ('大于等跳 .Lout' if nm.startswith('RO1') else '小于等跳 .Lout2')
        jump_line = '跳转 .Lh' if nm.startswith('RO1') else '跳转 .Lh2'
        if rc != 0 or not c or c['ro'] != 1 or act.count('比较64 r8, 10') != 2 or want_inv not in act or jump_line in act:
            bad.append('循环旋转 %s: rc=%d cnt=%s act=%r' % (nm, rc, c, act))
        rexe = os.path.join(w, 'ro.exe')
        ra, _ = run([ASM, o, '-o', rexe])
        if ra != 0:
            bad.append('循环旋转 %s: asm_zh 汇编失败 rc=%d' % (nm, ra))
        o_off = os.path.join(w, 'ro.noro.asm')
        rc_off, out_off = run([opt, src, '-o', o_off, '--peep-only', '--no-ro'])
        c2 = counts(out_off)
        act2 = active_text(o_off)
        if rc_off != 0 or not c2 or c2['ro'] != 0 or jump_line not in act2:
            bad.append('循环旋转 %s: --no-ro 隔离失败 rc=%d cnt=%s' % (nm, rc_off, c2))
        print('循环旋转 %s 全开=%s 关ro=%s' % (nm, c, c2))
    RO_NEGS = [
        ('头测试无比较/测试（不自足置旗）',
         '_入口:\n.Lh:\n    移64 r9, r8\n    非零跳 .Lout\n    加64 r9, 1\n    加64 r8, 1\n    跳转 .Lh\n.Lout:\n    移动 r0, r9\n    返回\n'),
        ('体内 @QCCSKIP',
         '_入口:\n.Lh:\n    比较64 r8, 10\n    大于等跳 .Lout\n; @QCCSKIP guard\n    加64 r8, 1\n    跳转 .Lh\n.Lout:\n    返回\n'),
        ('latch 后非出口标号',
         '_入口:\n.Lh:\n    比较64 r8, 10\n    大于等跳 .Lout\n    加64 r8, 1\n    跳转 .Lh\n    移动 r0, 0\n.Lout:\n    返回\n'),
        ('不可逆条件跳（高于跳）',
         '_入口:\n.Lh:\n    比较64 r8, 10\n    高于跳 .Lout\n    加64 r8, 1\n    跳转 .Lh\n.Lout:\n    返回\n'),
        ('头测试含 rip 相对寻址',
         '_入口:\n.Lh:\n    取静32 eax, [rip+179467784]\n    测试 eax, eax\n    为零跳 .Lout\n    加64 r8, 1\n    跳转 .Lh\n.Lout:\n    返回\n'),
    ]
    for nm, body in RO_NEGS:
        src = os.path.join(w, 'ron.asm')
        io.open(src, 'w', encoding='utf-8', newline='\n').write(body)
        o = os.path.join(w, 'ron.asm.out')
        rc, out = run([opt, src, '-o', o, '--peep-only'])
        c = counts(out)
        if rc != 0 or not c or c['ro'] != 0:
            bad.append('循环旋转 负例(%s): rc=%d cnt=%s' % (nm, rc, c))
    print('循环旋转负例 5 项 ro=0')

    # ===== Gate 6.16：环对齐（la，--no-la）专项 =====
    LA1 = ('_入口:\n'
           '    移动 r8, 0\n'
           '.Lh:\n'
           '    比较64 r8, 10\n'
           '    大于等跳 .Lout\n'
           '    加64 r9, 1\n'
           '    加64 r8, 1\n'
           '    跳转 .Lh\n'
           '.Lout:\n'
           '    移动 r0, r9\n'
           '    返回\n')
    src = os.path.join(w, 'la1.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(LA1)
    o = os.path.join(w, 'la1.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    act = active_text(o)
    if rc != 0 or not c or c['la'] != 1 or '.对齐 32' not in act:
        bad.append('环对齐 LA1: rc=%d cnt=%s' % (rc, c))
    rexe = os.path.join(w, 'la1.exe')
    ra, _ = run([ASM, o, '-o', rexe])
    if ra != 0:
        bad.append('环对齐 LA1: asm_zh 汇编失败 rc=%d' % ra)
    o_off = os.path.join(w, 'la1.nola.asm')
    rc_off, out_off = run([opt, src, '-o', o_off, '--peep-only', '--no-la'])
    c2 = counts(out_off)
    if rc_off != 0 or not c2 or c2['la'] != 0 or '.对齐 32' in active_text(o_off):
        bad.append('环对齐 LA1: --no-la 隔离失败 rc=%d cnt=%s' % (rc_off, c2))
    o_noro = os.path.join(w, 'la1.noro.asm')
    rc_nr, out_nr = run([opt, src, '-o', o_noro, '--peep-only', '--no-ro'])
    c3 = counts(out_nr)
    act3 = active_text(o_noro)
    if rc_nr != 0 or not c3 or c3['la'] != 1 or c3['ro'] != 0 or '.对齐 32' not in act3 or '.Lh:' not in act3:
        bad.append('环对齐 LA1(--no-ro 未旋转环): rc=%d cnt=%s act=%r' % (rc_nr, c3, act3))
    print('环对齐 LA1 全开=%s 关la=%s 关ro=%s' % (c, c2, c3))
    # 中环（65..96 原始行）→ .对齐 64（Gate 6.63）
    lines = ['_入口:', '    移动 r8, 0', '.Lh:', '    比较64 r8, 10', '    大于等跳 .Lout']
    for _ in range(70):
        lines.append('    加64 r9, 1')
    lines += ['    加64 r8, 1', '    跳转 .Lh', '.Lout:', '    移动 r0, r9', '    返回']
    src = os.path.join(w, 'la_mid.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write('\n'.join(lines) + '\n')
    o = os.path.join(w, 'la_mid.out')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    if rc != 0 or not c or c['la'] != 1 or '.对齐 64' not in active_text(o):
        bad.append('环对齐 正例(中环65..96行->对齐64): rc=%d cnt=%s' % (rc, c))
    # 大环（>96 原始行）不对齐
    lines = ['_入口:', '    移动 r8, 0', '.Lh:', '    比较64 r8, 10', '    大于等跳 .Lout']
    for _ in range(100):
        lines.append('    加64 r9, 1')
    lines += ['    加64 r8, 1', '    跳转 .Lh', '.Lout:', '    移动 r0, r9', '    返回']
    src = os.path.join(w, 'la_big.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write('\n'.join(lines) + '\n')
    o = os.path.join(w, 'la_big.out')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    if rc != 0 or not c or c['la'] != 0:
        bad.append('环对齐 负例(大环>96行): rc=%d cnt=%s' % (rc, c))
    # 守卫函数（@QCCSKIP）内不对齐
    src = os.path.join(w, 'la_guard.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(
        '_入口:\n; @QCCSKIP guard\n.Lh:\n    比较64 r8, 10\n    大于等跳 .Lout\n'
        '    加64 r8, 1\n    跳转 .Lh\n.Lout:\n    返回\n')
    o = os.path.join(w, 'la_guard.out')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    if rc != 0 or not c or c['la'] != 0:
        bad.append('环对齐 负例(@QCCSKIP 守卫函数): rc=%d cnt=%s' % (rc, c))
    print('环对齐负例 2 项 la=0')

    # ===== Gate 6.17：逆跳折（bj，--no-bj）专项 =====
    BJ1 = ('_入口:\n'
           '    比较64 r8, 10\n'
           '    大于等跳 .Lx\n'
           '    跳转 .Ly\n'
           '.Lx:\n'
           '    移动 r0, 1\n'
           '    返回\n'
           '.Ly:\n'
           '    移动 r0, 2\n'
           '    返回\n')
    src = os.path.join(w, 'bj1.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(BJ1)
    o = os.path.join(w, 'bj1.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    act = active_text(o)
    if rc != 0 or not c or c['bj'] != 1 or '小跳 .Ly' not in act or '大于等跳 .Lx' in act or '跳转 .Ly' in act:
        bad.append('逆跳折 BJ1: rc=%d cnt=%s act=%r' % (rc, c, act))
    rexe = os.path.join(w, 'bj1.exe')
    ra, _ = run([ASM, o, '-o', rexe])
    if ra != 0:
        bad.append('逆跳折 BJ1: asm_zh 汇编失败 rc=%d' % ra)
    o_off = os.path.join(w, 'bj1.nobj.asm')
    rc_off, out_off = run([opt, src, '-o', o_off, '--peep-only', '--no-bj'])
    c2 = counts(out_off)
    act2 = active_text(o_off)
    if rc_off != 0 or not c2 or c2['bj'] != 0 or '大于等跳 .Lx' not in act2 or '跳转 .Ly' not in act2:
        bad.append('逆跳折 BJ1: --no-bj 隔离失败 rc=%d cnt=%s' % (rc_off, c2))
    print('逆跳折 BJ1 全开=%s 关bj=%s' % (c, c2))
    BJ_NEGS = [
        ('k+2 标号不匹配',
         '_入口:\n    比较64 r8, 10\n    大于等跳 .Lx\n    跳转 .Ly\n.Lz:\n    移动 r0, 1\n    返回\n.Lx:\n    返回\n.Ly:\n    返回\n'),
        ('k+1 非跳转',
         '_入口:\n    比较64 r8, 10\n    大于等跳 .Lx\n    加64 r8, 1\n.Lx:\n    返回\n'),
        ('不可逆条件跳(高于跳)',
         '_入口:\n    比较64 r8, 10\n    高于跳 .Lx\n    跳转 .Ly\n.Lx:\n    返回\n.Ly:\n    返回\n'),
    ]
    for nm, body in BJ_NEGS:
        src = os.path.join(w, 'bjn.asm')
        io.open(src, 'w', encoding='utf-8', newline='\n').write(body)
        o = os.path.join(w, 'bjn.asm.out')
        rc, out = run([opt, src, '-o', o, '--peep-only'])
        c = counts(out)
        if rc != 0 or not c or c['bj'] != 0:
            bad.append('逆跳折 负例(%s): rc=%d cnt=%s' % (nm, rc, c))
    print('逆跳折负例 3 项 bj=0')

    # ===== Gate 6.18：if-elimination 布尔物化（ie，--no-ie）专项 =====
    IE1 = ('_入口:\n'
           '    测试 r0, r0\n'
           '    为零跳 .Lelse\n'
           '    移动 r0, 1\n'
           '    跳转 .Lend\n'
           '.Lelse:\n'
           '    移动 r0, 0\n'
           '.Lend:\n'
           '    返回\n')
    src = os.path.join(w, 'ie1.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(IE1)
    o = os.path.join(w, 'ie1.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    act = active_text(o)
    if rc != 0 or not c or c['ie'] != 1 or '置不等 al' not in act or '零扩展 eax, al' not in act or '为零跳 .Lelse' in act or '跳转 .Lend' in act or '移动 r0, 1' in act or '移动 r0, 0' in act:
        bad.append('布尔物化 IE1: rc=%d cnt=%s act=%r' % (rc, c, act))
    rexe = os.path.join(w, 'ie1.exe')
    ra, _ = run([ASM, o, '-o', rexe])
    if ra != 0:
        bad.append('布尔物化 IE1: asm_zh 汇编失败 rc=%d' % ra)
    o_off = os.path.join(w, 'ie1.noie.asm')
    rc_off, out_off = run([opt, src, '-o', o_off, '--peep-only', '--no-ie'])
    c2 = counts(out_off)
    act2 = active_text(o_off)
    if rc_off != 0 or not c2 or c2['ie'] != 0 or '为零跳 .Lelse' not in act2 or '跳转 .Lend' not in act2:
        bad.append('布尔物化 IE1: --no-ie 隔离失败 rc=%d cnt=%s' % (rc_off, c2))
    # 极性反转正例：then=0 else=1 ⟹ 直接用 cc（为零跳 ⟹ 置等 al）
    IE2 = ('_入口:\n'
           '    比较 r1, r2\n'
           '    为零跳 .Lelse\n'
           '    移动 r0, 0\n'
           '    跳转 .Lend\n'
           '.Lelse:\n'
           '    移动 r0, 1\n'
           '.Lend:\n'
           '    返回\n')
    src2 = os.path.join(w, 'ie2.asm')
    io.open(src2, 'w', encoding='utf-8', newline='\n').write(IE2)
    o2 = os.path.join(w, 'ie2.all.asm')
    rc2, out2 = run([opt, src2, '-o', o2, '--peep-only'])
    c2b = counts(out2)
    act2b = active_text(o2)
    if rc2 != 0 or not c2b or c2b['ie'] != 1 or '置等 al' not in act2b or '置不等 al' in act2b:
        bad.append('布尔物化 IE2(极性): rc=%d cnt=%s act=%r' % (rc2, c2b, act2b))
    rexe2 = os.path.join(w, 'ie2.exe')
    ra2, _ = run([ASM, o2, '-o', rexe2])
    if ra2 != 0:
        bad.append('布尔物化 IE2: asm_zh 汇编失败 rc=%d' % ra2)
    print('布尔物化 IE1/IE2 全开=%s 关ie=%s' % (c, c2))
    IE_NEGS = [
        ('值非0/1不折',
         '_入口:\n    测试 r0, r0\n    为零跳 .Lelse\n    移动 r0, 2\n    跳转 .Lend\n.Lelse:\n    移动 r0, 1\n.Lend:\n    返回\n'),
        ('目标非r0不折',
         '_入口:\n    测试 r0, r0\n    为零跳 .Lelse\n    移动 r1, 1\n    跳转 .Lend\n.Lelse:\n    移动 r1, 0\n.Lend:\n    返回\n'),
        ('缺少跳转不折',
         '_入口:\n    测试 r0, r0\n    为零跳 .Lelse\n    移动 r0, 1\n    加64 r1, 2\n.Lelse:\n    移动 r0, 0\n.Lend:\n    返回\n'),
        ('结束标号不匹配',
         '_入口:\n    测试 r0, r0\n    为零跳 .Lelse\n    移动 r0, 1\n    跳转 .Lother\n.Lelse:\n    移动 r0, 0\n.Lend:\n    返回\n'),
        ('else标号重定义不折',
         '_入口:\n    测试 r0, r0\n    为零跳 .Lelse\n    移动 r0, 1\n    跳转 .Lend\n.Lelse:\n    移动 r0, 0\n.Lend:\n    跳转 .Lz\n.Lelse:\n    返回\n.Lz:\n    返回\n'),
        ('前条非比较测试不折',
         '_入口:\n    移动 r0, 1\n    为零跳 .Lelse\n    移动 r0, 1\n    跳转 .Lend\n.Lelse:\n    移动 r0, 0\n.Lend:\n    返回\n'),
        ('else标号未定义不折',
         '_入口:\n    测试 r0, r0\n    为零跳 .Lmissing\n    移动 r0, 1\n    跳转 .Lend\n.Lelse:\n    移动 r0, 0\n.Lend:\n    返回\n'),
    ]
    for nm, body in IE_NEGS:
        src = os.path.join(w, 'ien.asm')
        io.open(src, 'w', encoding='utf-8', newline='\n').write(body)
        o = os.path.join(w, 'ien.asm.out')
        rc, out = run([opt, src, '-o', o, '--peep-only'])
        c = counts(out)
        if rc != 0 or not c or c['ie'] != 0:
            bad.append('布尔物化 负例(%s): rc=%d cnt=%s' % (nm, rc, c))
    print('布尔物化负例 6 项 ie=0')
    # 共享 else 标签（短路条件链）：半折 —— 保留 跳转 .Lend 与 else 块，其它进入 .Lelse 的路径不受影响
    IE3 = ('_入口:\n'
           '    测试 r1, r1\n'
           '    为零跳 .Lelse\n'
           '    加64 r1, 1\n'
           '    测试 r0, r0\n'
           '    为零跳 .Lelse\n'
           '    移动 r0, 1\n'
           '    跳转 .Lend\n'
           '.Lelse:\n'
           '    移动 r0, 0\n'
           '.Lend:\n'
           '    返回\n')
    src3 = os.path.join(w, 'ie3.asm')
    io.open(src3, 'w', encoding='utf-8', newline='\n').write(IE3)
    o3 = os.path.join(w, 'ie3.all.asm')
    rc3, out3 = run([opt, src3, '-o', o3, '--peep-only'])
    c3 = counts(out3)
    act3 = active_text(o3)
    if rc3 != 0 or not c3 or c3['ie'] != 1 or '置不等 al' not in act3 or '零扩展 eax, al' not in act3 or act3.count('为零跳 .Lelse') != 1 or '跳转 .Lend' not in act3:
        bad.append('布尔物化 IE3(共享else半折): rc=%d cnt=%s act=%r' % (rc3, c3, act3))
    rexe3 = os.path.join(w, 'ie3.exe')
    ra3, _ = run([ASM, o3, '-o', rexe3])
    if ra3 != 0:
        bad.append('布尔物化 IE3: asm_zh 汇编失败 rc=%d' % ra3)
    print('布尔物化 IE3(共享else) 全开=%s' % c3)

    # ===== Gate 6.19：置测折（bf，--no-bf）专项 =====
    BF1 = ('_入口:\n'
           '    比较 r1, r2\n'
           '    置等 al\n'
           '    零扩展 eax, al\n'
           '    测试 r0, r0\n'
           '    为零跳 .Lelse\n'
           '    移动 r0, 1\n'
           '    跳转 .Lend\n'
           '.Lelse:\n'
           '    移动 r0, 0\n'
           '.Lend:\n'
           '    返回\n')
    src = os.path.join(w, 'bf1.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(BF1)
    o = os.path.join(w, 'bf1.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    act = active_text(o)
    if rc != 0 or not c or c['bf'] != 1 or c['ie'] != 1 or '置等 al' not in act or '零扩展 eax, al' not in act or '测试 r0, r0' in act or '为零跳' in act or '跳转' in act or '移动 r0, 1' in act or '移动 r0, 0' in act or '.Lelse:' not in act or '.Lend:' not in act:
        bad.append('置测折 BF1(合并保留cc): rc=%d cnt=%s act=%r' % (rc, c, act))
    rexe = os.path.join(w, 'bf1.exe')
    ra, _ = run([ASM, o, '-o', rexe])
    if ra != 0:
        bad.append('置测折 BF1: asm_zh 汇编失败 rc=%d' % ra)
    o_off = os.path.join(w, 'bf1.nobf.asm')
    rc_off, out_off = run([opt, src, '-o', o_off, '--peep-only', '--no-bf'])
    c2 = counts(out_off)
    act2 = active_text(o_off)
    if rc_off != 0 or not c2 or c2['bf'] != 0 or c2['ie'] != 1 or '置不等 al' not in act2 or '为零跳 .Lelse' in act2:
        bad.append('置测折 BF1: --no-bf 隔离失败 rc=%d cnt=%s' % (rc_off, c2))
    print('置测折 BF1(合并保留cc) 全开=%s 关bf=%s' % (c, c2))

    BF2 = ('_入口:\n'
           '    比较 r1, r2\n'
           '    置等 al\n'
           '    零扩展 eax, al\n'
           '    测试 r0, r0\n'
           '    为零跳 .Lelse\n'
           '    移动 r0, 0\n'
           '    跳转 .Lend\n'
           '.Lelse:\n'
           '    移动 r0, 1\n'
           '.Lend:\n'
           '    返回\n')
    src2 = os.path.join(w, 'bf2.asm')
    io.open(src2, 'w', encoding='utf-8', newline='\n').write(BF2)
    o2 = os.path.join(w, 'bf2.all.asm')
    rc2, out2 = run([opt, src2, '-o', o2, '--peep-only'])
    c2b = counts(out2)
    act2b = active_text(o2)
    if rc2 != 0 or not c2b or c2b['bf'] != 1 or c2b['ie'] != 1 or '置不等 al' not in act2b or '置等 al' in act2b or '测试 r0, r0' in act2b:
        bad.append('置测折 BF2(取反): rc=%d cnt=%s act=%r' % (rc2, c2b, act2b))
    rexe2 = os.path.join(w, 'bf2.exe')
    ra2, _ = run([ASM, o2, '-o', rexe2])
    if ra2 != 0:
        bad.append('置测折 BF2: asm_zh 汇编失败 rc=%d' % ra2)
    print('置测折 BF2(合并取反) 全开=%s' % c2b)

    BF3 = ('_入口:\n'
           '    比较 r1, r2\n'
           '    置等 al\n'
           '    零扩展 eax, al\n'
           '    测试 r0, r0\n'
           '    为零跳 .Ldone\n'
           '    移动 r3, 5\n'
           '.Ldone:\n'
           '    返回\n')
    src3 = os.path.join(w, 'bf3.asm')
    io.open(src3, 'w', encoding='utf-8', newline='\n').write(BF3)
    o3 = os.path.join(w, 'bf3.all.asm')
    rc3, out3 = run([opt, src3, '-o', o3, '--peep-only'])
    c3b = counts(out3)
    act3b = active_text(o3)
    if rc3 != 0 or not c3b or c3b['bf'] != 1 or '非零跳 .Ldone' not in act3b or '测试 r0, r0' in act3b or '置等 al' not in act3b or '零扩展 eax, al' not in act3b:
        bad.append('置测折 BF3(单形态): rc=%d cnt=%s act=%r' % (rc3, c3b, act3b))
    rexe3 = os.path.join(w, 'bf3.exe')
    ra3, _ = run([ASM, o3, '-o', rexe3])
    if ra3 != 0:
        bad.append('置测折 BF3: asm_zh 汇编失败 rc=%d' % ra3)
    print('置测折 BF3(单形态) 全开=%s' % c3b)

    BF_NEGS = [
        ('测试非r0不折',
         '_入口:\n    比较 r1, r2\n    置等 al\n    零扩展 eax, al\n    测试 r1, r1\n    为零跳 .Lx\n.Lx:\n    返回\n'),
        ('无零扩展不折',
         '_入口:\n    比较 r1, r2\n    置等 al\n    测试 r0, r0\n    为零跳 .Lx\n.Lx:\n    返回\n'),
        ('零扩展非eax不折',
         '_入口:\n    比较 r1, r2\n    置等 al\n    零扩展 ecx, cl\n    测试 r0, r0\n    为零跳 .Lx\n.Lx:\n    返回\n'),
        ('jcc非零极性不折',
         '_入口:\n    比较 r1, r2\n    置等 al\n    零扩展 eax, al\n    测试 r0, r0\n    小跳 .Lx\n.Lx:\n    返回\n'),
        ('无置cc不折',
         '_入口:\n    移动 r1, 2\n    零扩展 eax, al\n    测试 r0, r0\n    为零跳 .Lx\n.Lx:\n    返回\n'),
    ]
    for nm, body in BF_NEGS:
        src = os.path.join(w, 'bfn.asm')
        io.open(src, 'w', encoding='utf-8', newline='\n').write(body)
        o = os.path.join(w, 'bfn.asm.out')
        rc, out = run([opt, src, '-o', o, '--peep-only'])
        c = counts(out)
        if rc != 0 or not c or c['bf'] != 0:
            bad.append('置测折 负例(%s): rc=%d cnt=%s' % (nm, rc, c))
    print('置测折负例 5 项 bf=0')

    # ===== Gate 6.20：布尔条件跳化约（jc，--no-jc）专项 =====
    JC1 = ('_入口:\n    比较 r1, r2\n    置等 al\n    零扩展 eax, al\n    测试 r0, r0\n    小跳 .Lx\n    移动 r3, 7\n.Lx:\n    返回\n')
    src = os.path.join(w, 'jc1.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(JC1)
    o = os.path.join(w, 'jc1.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    act = active_text(o)
    if rc != 0 or not c or c['jc'] != 1 or '测试 r0, r0' in act or '小跳' in act:
        bad.append('条件化约 JC1(恒假删): rc=%d cnt=%s act=%r' % (rc, c, act))
    ra, _ = run([ASM, o, '-o', os.path.join(w, 'jc1.exe')])
    if ra != 0:
        bad.append('条件化约 JC1: asm_zh 汇编失败 rc=%d' % ra)
    o_off = os.path.join(w, 'jc1.nojc.asm')
    rc_off, out_off = run([opt, src, '-o', o_off, '--peep-only', '--no-jc'])
    c2 = counts(out_off)
    act2 = active_text(o_off)
    if rc_off != 0 or not c2 or c2['jc'] != 0 or '测试 r0, r0' not in act2 or '小跳 .Lx' not in act2:
        bad.append('条件化约 JC1: --no-jc 隔离失败 rc=%d cnt=%s' % (rc_off, c2))
    print('条件化约 JC1(恒假删) 全开=%s 关jc=%s' % (c, c2))

    JC2 = ('_入口:\n    比较 r1, r2\n    置等 al\n    零扩展 eax, al\n    测试 r0, r0\n    大于等跳 .Lx\n    移动 r3, 7\n.Lx:\n    返回\n')
    src2 = os.path.join(w, 'jc2.asm')
    io.open(src2, 'w', encoding='utf-8', newline='\n').write(JC2)
    o2 = os.path.join(w, 'jc2.all.asm')
    rc2, out2 = run([opt, src2, '-o', o2, '--peep-only'])
    c2b = counts(out2)
    act2b = active_text(o2)
    if rc2 != 0 or not c2b or c2b['jc'] != 1 or '跳转 .Lx' not in act2b or '测试 r0, r0' in act2b or '大于等跳' in act2b:
        bad.append('条件化约 JC2(恒真转跳转): rc=%d cnt=%s act=%r' % (rc2, c2b, act2b))
    ra2, _ = run([ASM, o2, '-o', os.path.join(w, 'jc2.exe')])
    if ra2 != 0:
        bad.append('条件化约 JC2: asm_zh 汇编失败 rc=%d' % ra2)
    print('条件化约 JC2(恒真转跳转) 全开=%s' % c2b)

    JC3 = ('_入口:\n    比较 r1, r2\n    置等 al\n    零扩展 eax, al\n    测试 r0, r0\n    大跳 .Lx\n    移动 r3, 7\n.Lx:\n    返回\n')
    src3 = os.path.join(w, 'jc3.asm')
    io.open(src3, 'w', encoding='utf-8', newline='\n').write(JC3)
    o3 = os.path.join(w, 'jc3.all.asm')
    rc3, out3 = run([opt, src3, '-o', o3, '--peep-only'])
    c3b = counts(out3)
    act3b = active_text(o3)
    if rc3 != 0 or not c3b or c3b['jc'] != 1 or '为零跳 .Lx' not in act3b or '大跳' in act3b or '测试 r0, r0' in act3b:
        bad.append('条件化约 JC3(大跳→cc): rc=%d cnt=%s act=%r' % (rc3, c3b, act3b))
    ra3, _ = run([ASM, o3, '-o', os.path.join(w, 'jc3.exe')])
    if ra3 != 0:
        bad.append('条件化约 JC3: asm_zh 汇编失败 rc=%d' % ra3)
    print('条件化约 JC3(大跳→cc) 全开=%s' % c3b)

    JC4 = ('_入口:\n    比较 r1, r2\n    置等 al\n    零扩展 eax, al\n    测试 r0, r0\n    小于等跳 .Lx\n    移动 r3, 7\n.Lx:\n    返回\n')
    src4 = os.path.join(w, 'jc4.asm')
    io.open(src4, 'w', encoding='utf-8', newline='\n').write(JC4)
    o4 = os.path.join(w, 'jc4.all.asm')
    rc4, out4 = run([opt, src4, '-o', o4, '--peep-only'])
    c4 = counts(out4)
    act4 = active_text(o4)
    if rc4 != 0 or not c4 or c4['jc'] != 1 or '非零跳 .Lx' not in act4 or '小于等跳' in act4 or '测试 r0, r0' in act4:
        bad.append('条件化约 JC4(小于等跳→!cc): rc=%d cnt=%s act=%r' % (rc4, c4, act4))
    ra4, _ = run([ASM, o4, '-o', os.path.join(w, 'jc4.exe')])
    if ra4 != 0:
        bad.append('条件化约 JC4: asm_zh 汇编失败 rc=%d' % ra4)
    print('条件化约 JC4(小于等跳→!cc) 全开=%s' % c4)

    JC5 = ('_入口:\n    比较 r1, r2\n    置高 al\n    零扩展 eax, al\n    测试 r0, r0\n    为零跳 .Lx\n    移动 r3, 7\n.Lx:\n    返回\n')
    src5 = os.path.join(w, 'jc5.asm')
    io.open(src5, 'w', encoding='utf-8', newline='\n').write(JC5)
    o5 = os.path.join(w, 'jc5.all.asm')
    rc5, out5 = run([opt, src5, '-o', o5, '--peep-only'])
    c5 = counts(out5)
    act5 = active_text(o5)
    if rc5 != 0 or not c5 or c5['jc'] != 1 or '低于等跳 .Lx' not in act5 or '测试 r0, r0' in act5:
        bad.append('条件化约 JC5(置高逆→低于等跳): rc=%d cnt=%s act=%r' % (rc5, c5, act5))
    ra5, _ = run([ASM, o5, '-o', os.path.join(w, 'jc5.exe')])
    if ra5 != 0:
        bad.append('条件化约 JC5: asm_zh 汇编失败 rc=%d' % ra5)
    print('条件化约 JC5(置高逆→低于等跳) 全开=%s' % c5)
    JC_NEGS = [
        ('未映射jcc不折',
         '_入口:\n    比较 r1, r2\n    置等 al\n    零扩展 eax, al\n    测试 r0, r0\n    低于等跳 .Lx\n    移动 r3, 7\n.Lx:\n    返回\n'),
        ('测试非r0不折',
         '_入口:\n    比较 r1, r2\n    置等 al\n    零扩展 eax, al\n    测试 r1, r1\n    大跳 .Lx\n    移动 r3, 7\n.Lx:\n    返回\n'),
        ('无零扩展不折',
         '_入口:\n    比较 r1, r2\n    置等 al\n    测试 r0, r0\n    大跳 .Lx\n    移动 r3, 7\n.Lx:\n    返回\n'),
    ]
    for nm, body in JC_NEGS:
        src = os.path.join(w, 'jcn.asm')
        io.open(src, 'w', encoding='utf-8', newline='\n').write(body)
        o = os.path.join(w, 'jcn.asm.out')
        rc, out = run([opt, src, '-o', o, '--peep-only'])
        c = counts(out)
        if rc != 0 or not c or c['jc'] != 0:
            bad.append('条件化约 负例(%s): rc=%d cnt=%s' % (nm, rc, c))
    print('条件化约负例 3 项 jc=0')

    # ===== Gate 6.21：存取同址折（sl，--no-sl）专项 =====
    SL1 = ('_入口:\n    存帧32 [rbp-8], r0\n    取帧32 r0, [rbp-8]\n    移64 r1, r0\n    返回\n')
    src = os.path.join(w, 'sl1.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(SL1)
    o = os.path.join(w, 'sl1.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    act = active_text(o)
    if rc != 0 or not c or c['sl'] != 1 or '存帧32 [rbp-8], r0' not in act or '取帧32 r0, [rbp-8]' in act:
        bad.append('存取同址折 SL1(帧32): rc=%d cnt=%s act=%r' % (rc, c, act))
    ra, _ = run([ASM, o, '-o', os.path.join(w, 'sl1.exe')])
    if ra != 0:
        bad.append('存取同址折 SL1: asm_zh 汇编失败 rc=%d' % ra)
    o_off = os.path.join(w, 'sl1.nosl.asm')
    rc_off, out_off = run([opt, src, '-o', o_off, '--peep-only', '--no-sl'])
    c2 = counts(out_off)
    act2 = active_text(o_off)
    if rc_off != 0 or not c2 or c2['sl'] != 0 or '存帧32 [rbp-8], r0' not in act2:
        bad.append('存取同址折 SL1: --no-sl 隔离失败 rc=%d cnt=%s' % (rc_off, c2))
    print('存取同址折 SL1(帧32) 全开=%s 关sl=%s' % (c, c2))

    SL2 = ('_入口:\n    存帧64 [rbp-16], r1\n    取帧64 r1, [rbp-16]\n    移64 r2, r1\n    返回\n')
    src2 = os.path.join(w, 'sl2.asm')
    io.open(src2, 'w', encoding='utf-8', newline='\n').write(SL2)
    o2 = os.path.join(w, 'sl2.all.asm')
    rc2, out2 = run([opt, src2, '-o', o2, '--peep-only'])
    c2b = counts(out2)
    act2b = active_text(o2)
    if rc2 != 0 or not c2b or c2b['sl'] != 1 or '取帧64 r1, [rbp-16]' in act2b:
        bad.append('存取同址折 SL2(帧64): rc=%d cnt=%s act=%r' % (rc2, c2b, act2b))
    ra2, _ = run([ASM, o2, '-o', os.path.join(w, 'sl2.exe')])
    if ra2 != 0:
        bad.append('存取同址折 SL2: asm_zh 汇编失败 rc=%d' % ra2)
    print('存取同址折 SL2(帧64) 全开=%s' % c2b)

    SL_NEGS = [
        ('址不同不折',
         '_入口:\n    存帧32 [rbp-8], r0\n    取帧32 r0, [rbp-16]\n    移64 r1, r0\n    返回\n'),
        ('寄不同不折',
         '_入口:\n    存帧32 [rbp-8], r0\n    取帧32 r1, [rbp-8]\n    移64 r1, r0\n    返回\n'),
        ('宽不同不折',
         '_入口:\n    存帧32 [rbp-8], r0\n    取帧64 r0, [rbp-8]\n    移64 r1, r0\n    返回\n'),
        ('非紧邻不折',
         '_入口:\n    存帧32 [rbp-8], r0\n    加64 r0, 1\n    取帧32 r0, [rbp-8]\n    移64 r1, r0\n    返回\n'),
    ]
    for nm, body in SL_NEGS:
        src = os.path.join(w, 'sln.asm')
        io.open(src, 'w', encoding='utf-8', newline='\n').write(body)
        o = os.path.join(w, 'sln.asm.out')
        rc, out = run([opt, src, '-o', o, '--peep-only'])
        c = counts(out)
        if rc != 0 or not c or c['sl'] != 0:
            bad.append('存取同址折 负例(%s): rc=%d cnt=%s' % (nm, rc, c))
    print('存取同址折负例 4 项 sl=0')
    # Gate 6.22 扩展：跨删除有效相邻（中间仅被删指令，无标号）
    SL3 = ('_入口:\n    存帧32 [rbp-8], r0\n    加栈 0\n    取帧32 r0, [rbp-8]\n    移64 r1, r0\n    返回\n')
    src = os.path.join(w, 'sl3.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(SL3)
    o = os.path.join(w, 'sl3.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    act = active_text(o)
    if rc != 0 or not c or c['sl'] != 1 or '取帧32 r0, [rbp-8]' in act:
        bad.append('存取同址折 SL3(跨删除): rc=%d cnt=%s act=%r' % (rc, c, act))
    ra, _ = run([ASM, o, '-o', os.path.join(w, 'sl3.exe')])
    if ra != 0:
        bad.append('存取同址折 SL3: asm_zh 汇编失败 rc=%d' % ra)
    print('存取同址折 SL3(跨删除) 全开=%s' % c)
    SL4 = ('_入口:\n    存帧32 [rbp-8], r0\n    加栈 0\n.Lx:\n    取帧32 r0, [rbp-8]\n    移64 r1, r0\n    返回\n')
    src = os.path.join(w, 'sl4.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(SL4)
    o = os.path.join(w, 'sl4.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    if rc != 0 or not c or c['sl'] != 0:
        bad.append('存取同址折 SL4(中间标号拒): rc=%d cnt=%s' % (rc, c))
    print('存取同址折 SL4(中间标号拒) 全开=%s' % c)
    # Gate 6.23 扩展：压栈 rD 后紧接 取栈64 rD,[rsp+0]（同寄回读）⟹ 删回读
    SL5 = ('_入口:\n    压栈 r0\n    取栈64 r0, [rsp+0]\n    移64 r1, r0\n    返回\n')
    src = os.path.join(w, 'sl5.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(SL5)
    o = os.path.join(w, 'sl5.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    act = active_text(o)
    if rc != 0 or not c or c['sl'] != 1 or '取栈64 r0, [rsp+0]' in act or '压栈 r0' not in act:
        bad.append('存取同址折 SL5(压栈回读): rc=%d cnt=%s act=%r' % (rc, c, act))
    ra, _ = run([ASM, o, '-o', os.path.join(w, 'sl5.exe')])
    if ra != 0:
        bad.append('存取同址折 SL5: asm_zh 汇编失败 rc=%d' % ra)
    print('存取同址折 SL5(压栈回读) 全开=%s' % c)
    SL6 = ('_入口:\n    压栈 r0\n    取栈64 r1, [rsp+0]\n    移64 r1, r0\n    返回\n')
    src = os.path.join(w, 'sl6.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(SL6)
    o = os.path.join(w, 'sl6.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    if rc != 0 or not c or c['sl'] != 0:
        bad.append('存取同址折 SL6(压栈异寄拒): rc=%d cnt=%s' % (rc, c))
    print('存取同址折 SL6(压栈异寄拒) 全开=%s' % c)
    SL7 = ('_入口:\n    压栈 r0\n.Lx:\n    取栈64 r0, [rsp+0]\n    移64 r1, r0\n    返回\n')
    src = os.path.join(w, 'sl7.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(SL7)
    o = os.path.join(w, 'sl7.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    if rc != 0 or not c or c['sl'] != 0:
        bad.append('存取同址折 SL7(中间标号拒): rc=%d cnt=%s' % (rc, c))
    print('存取同址折 SL7(中间标号拒) 全开=%s' % c)

    # ===== Gate 6.24：装填后继融合（ef，--no-ef）专项 =====
    EF1 = ('_入口:\n    移动 r0, 48\n    移32 r11, r0\n    加64 r4, r11\n    取帧64 r0, [rbp-8]\n    返回\n')
    src = os.path.join(w, 'ef1.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(EF1)
    o = os.path.join(w, 'ef1.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    act = active_text(o)
    if rc != 0 or not c or c['ef'] != 1 or '移动 r11, 48' not in act or '移32 r11, r0' in act or '移动 r0, 48' in act:
        bad.append('装填融合 EF1(移32): rc=%d cnt=%s act=%r' % (rc, c, act))
    ra, _ = run([ASM, o, '-o', os.path.join(w, 'ef1.exe')])
    if ra != 0:
        bad.append('装填融合 EF1: asm_zh 汇编失败 rc=%d' % ra)
    o_off = os.path.join(w, 'ef1.noef.asm')
    rc_off, out_off = run([opt, src, '-o', o_off, '--peep-only', '--no-ef'])
    c2 = counts(out_off)
    if rc_off != 0 or not c2 or c2['ef'] != 0 or '移32 r11, r0' not in active_text(o_off):
        bad.append('装填融合 EF1: --no-ef 隔离失败 rc=%d cnt=%s' % (rc_off, c2))
    print('装填融合 EF1(移32) 全开=%s 关ef=%s' % (c, c2))

    EF2 = ('_入口:\n    移动 r0, 48\n    减 r3, r0\n    取帧32 r0, [rbp-8]\n    返回\n')
    src = os.path.join(w, 'ef2.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(EF2)
    o = os.path.join(w, 'ef2.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    act = active_text(o)
    if rc != 0 or not c or c['ef'] != 1 or '减 r3, 48' not in act or '减 r3, r0' in act or '移动 r0, 48' in act:
        bad.append('装填融合 EF2(减): rc=%d cnt=%s act=%r' % (rc, c, act))
    ra, _ = run([ASM, o, '-o', os.path.join(w, 'ef2.exe')])
    if ra != 0:
        bad.append('装填融合 EF2: asm_zh 汇编失败 rc=%d' % ra)
    print('装填融合 EF2(减) 全开=%s' % c)

    EF2b = ('_入口:\n    移动 r0, 5\n    比较 r1, r0\n    置小 al\n    零扩展 eax, al\n    返回\n')
    src = os.path.join(w, 'ef2b.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(EF2b)
    o = os.path.join(w, 'ef2b.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    act = active_text(o)
    if rc != 0 or not c or c['ef'] != 1 or '比较32 r1, 5' not in act or '比较 r1, r0' in act or '移动 r0, 5' in act:
        bad.append('装填融合 EF2b(比较置测): rc=%d cnt=%s act=%r' % (rc, c, act))
    ra, _ = run([ASM, o, '-o', os.path.join(w, 'ef2b.exe')])
    if ra != 0:
        bad.append('装填融合 EF2b: asm_zh 汇编失败 rc=%d' % ra)
    print('装填融合 EF2b(比较→比较32) 全开=%s' % c)

    EF3 = ('_入口:\n    移动 r0, 7\n    压栈 r0\n    取帧32 r0, [rbp-8]\n    返回\n')
    src = os.path.join(w, 'ef3.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(EF3)
    o = os.path.join(w, 'ef3.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    act = active_text(o)
    if rc != 0 or not c or c['ef'] != 1 or '压栈 7' not in act or '压栈 r0' in act or '移动 r0, 7' in act:
        bad.append('装填融合 EF3(压栈): rc=%d cnt=%s act=%r' % (rc, c, act))
    ra, _ = run([ASM, o, '-o', os.path.join(w, 'ef3.exe')])
    if ra != 0:
        bad.append('装填融合 EF3: asm_zh 汇编失败 rc=%d' % ra)
    print('装填融合 EF3(压栈) 全开=%s' % c)

    EF4 = ('_入口:\n    移动 r0, 5\n    符号扩展 r0, r0\n    压栈 r0\n    取帧32 r0, [rbp-8]\n    返回\n')
    src = os.path.join(w, 'ef4.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(EF4)
    o = os.path.join(w, 'ef4.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    act = active_text(o)
    if rc != 0 or not c or c['ef'] != 1 or '压栈 5' not in act or '符号扩展' in act or '压栈 r0' in act or '移动 r0, 5' in act:
        bad.append('装填融合 EF4(三层压栈): rc=%d cnt=%s act=%r' % (rc, c, act))
    ra, _ = run([ASM, o, '-o', os.path.join(w, 'ef4.exe')])
    if ra != 0:
        bad.append('装填融合 EF4: asm_zh 汇编失败 rc=%d' % ra)
    print('装填融合 EF4(三层压栈) 全开=%s' % c)

    EF5 = ('_入口:\n    移动 r0, 48\n    符号扩展 r0, r0\n    移64 r3, r0\n    加64 r4, r3\n    取帧64 r0, [rbp-8]\n    返回\n')
    src = os.path.join(w, 'ef5.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(EF5)
    o = os.path.join(w, 'ef5.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    act = active_text(o)
    if rc != 0 or not c or c['ef'] != 1 or '移动 r3, 48' not in act or '移64 r3, r0' in act or '符号扩展' in act or '移动 r0, 48' in act:
        bad.append('装填融合 EF5(三层移64): rc=%d cnt=%s act=%r' % (rc, c, act))
    ra, _ = run([ASM, o, '-o', os.path.join(w, 'ef5.exe')])
    if ra != 0:
        bad.append('装填融合 EF5: asm_zh 汇编失败 rc=%d' % ra)
    print('装填融合 EF5(三层移64) 全开=%s' % c)

    EF6 = ('_入口:\n    移动 r0, 7\n    存帧32 [rbp-8], r0\n.Lm:\n    取帧32 r0, [rbp-16]\n    返回\n')
    src = os.path.join(w, 'ef6.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(EF6)
    o = os.path.join(w, 'ef6.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    act = active_text(o)
    if rc != 0 or not c or c['ef'] != 1 or '存帧立32 [rbp-8], 7' not in act or '存帧32 [rbp-8], r0' in act or '移动 r0, 7' in act:
        bad.append('装填融合 EF6(存帧立32): rc=%d cnt=%s act=%r' % (rc, c, act))
    ra, _ = run([ASM, o, '-o', os.path.join(w, 'ef6.exe')])
    if ra != 0:
        bad.append('装填融合 EF6: asm_zh 汇编失败 rc=%d' % ra)
    print('装填融合 EF6(存帧立32) 全开=%s' % c)

    EF7 = ('_入口:\n    移动 r0, 7\n    存帧32 [rbp-8], r0\n.Lm:\n    加64 r1, r0\n    返回\n')
    src = os.path.join(w, 'ef7.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(EF7)
    o = os.path.join(w, 'ef7.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    if rc != 0 or not c or c['ef'] != 0:
        bad.append('装填融合 EF7 负例(存帧后活): rc=%d cnt=%s' % (rc, c))
    ra, _ = run([ASM, o, '-o', os.path.join(w, 'ef7.exe')])
    if ra != 0:
        bad.append('装填融合 EF7 负例: asm_zh 失败 rc=%d' % ra)
    print('装填融合 EF7(存帧后活 拒) 全开=%s' % c)

    EF8 = ('_入口:\n    移动 r0, 7\n    存静32 [rip+100], eax\n.Ls:\n    取帧32 r0, [rbp-16]\n    返回\n')
    src = os.path.join(w, 'ef8.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(EF8)
    o = os.path.join(w, 'ef8.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    act = active_text(o)
    if rc != 0 or not c or c['ef'] != 1 or '存静立32 [rip+100], 7' not in act or '存静32 [rip+100], eax' in act or '移动 r0, 7' in act:
        bad.append('装填融合 EF8(存静立32): rc=%d cnt=%s act=%r' % (rc, c, act))
    ra, _ = run([ASM, o, '-o', os.path.join(w, 'ef8.exe')])
    if ra != 0:
        bad.append('装填融合 EF8: asm_zh 汇编失败 rc=%d' % ra)
    print('装填融合 EF8(存静立32) 全开=%s' % c)

    EF9 = ('_入口:\n    移动 r0, 9\n    存静64 [rip+200], rax\n.Ls2:\n    取帧32 r0, [rbp-16]\n    返回\n')
    src = os.path.join(w, 'ef9.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(EF9)
    o = os.path.join(w, 'ef9.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    act = active_text(o)
    if rc != 0 or not c or c['ef'] != 1 or '存静立64 [rip+200], 9' not in act or '存静64 [rip+200], rax' in act or '移动 r0, 9' in act:
        bad.append('装填融合 EF9(存静立64): rc=%d cnt=%s act=%r' % (rc, c, act))
    ra, _ = run([ASM, o, '-o', os.path.join(w, 'ef9.exe')])
    if ra != 0:
        bad.append('装填融合 EF9: asm_zh 汇编失败 rc=%d' % ra)
    print('装填融合 EF9(存静立64) 全开=%s' % c)

    EF10 = ('_入口:\n    移动 r0, 7\n    存静32 [rip+100], eax\n.Ls:\n    加64 r1, r0\n    返回\n')
    src = os.path.join(w, 'ef10.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(EF10)
    o = os.path.join(w, 'ef10.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    if rc != 0 or not c or c['ef'] != 0:
        bad.append('装填融合 EF10 负例(存静后活): rc=%d cnt=%s' % (rc, c))
    ra, _ = run([ASM, o, '-o', os.path.join(w, 'ef10.exe')])
    if ra != 0:
        bad.append('装填融合 EF10 负例: asm_zh 失败 rc=%d' % ra)
    print('装填融合 EF10(存静后活 拒) 全开=%s' % c)

    EF11 = ('_入口:\n    移动 r0, 65\n    写字符 [r12], al\n    自增64 r12\n    取帧32 r0, [rbp-16]\n    返回\n')
    src = os.path.join(w, 'ef11.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(EF11)
    o = os.path.join(w, 'ef11.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    act = active_text(o)
    if rc != 0 or not c or c['ef'] != 1 or '写字符立 65' not in act or '写字符 [r12], al' in act or '移动 r0, 65' in act:
        bad.append('装填融合 EF11(写字符立): rc=%d cnt=%s act=%r' % (rc, c, act))
    ra, _ = run([ASM, o, '-o', os.path.join(w, 'ef11.exe')])
    if ra != 0:
        bad.append('装填融合 EF11: asm_zh 汇编失败 rc=%d' % ra)
    print('装填融合 EF11(写字符立) 全开=%s' % c)

    EF12 = ('_入口:\n    移动 r0, 65\n    写字符 [r12], al\n    加64 r1, r0\n    返回\n')
    src = os.path.join(w, 'ef12.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(EF12)
    o = os.path.join(w, 'ef12.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    if rc != 0 or not c or c['ef'] != 0:
        bad.append('装填融合 EF12 负例(写字符后活): rc=%d cnt=%s' % (rc, c))
    ra, _ = run([ASM, o, '-o', os.path.join(w, 'ef12.exe')])
    if ra != 0:
        bad.append('装填融合 EF12 负例: asm_zh 失败 rc=%d' % ra)
    print('装填融合 EF12(写字符后活 拒) 全开=%s' % c)

    EF13 = ('_入口:\n    移动 r0, 7\n    比较 r1, r0\n    为零跳 .Lx\n    移动 r0, 3\n    取帧32 r2, [rbp-8]\n    返回\n.Lx:\n    取帧32 r0, [rbp-16]\n    返回\n')
    src = os.path.join(w, 'ef13.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(EF13)
    o = os.path.join(w, 'ef13.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    act = active_text(o)
    if rc != 0 or not c or c['ef'] != 1 or '比较32 r1, 7' not in act or '比较 r1, r0' in act or '移动 r0, 7' in act:
        bad.append('装填融合 EF13(ef寄死 跨jcc): rc=%d cnt=%s act=%r' % (rc, c, act))
    ra, _ = run([ASM, o, '-o', os.path.join(w, 'ef13.exe')])
    if ra != 0:
        bad.append('装填融合 EF13: asm_zh 汇编失败 rc=%d' % ra)
    print('装填融合 EF13(跨jcc 两侧死) 全开=%s' % c)

    EF14 = ('_入口:\n    移动 r0, 7\n    比较 r1, r0\n    为零跳 .Lx\n    移动 r0, 3\n    返回\n.Lx:\n    加64 r2, r0\n    返回\n')
    src = os.path.join(w, 'ef14.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(EF14)
    o = os.path.join(w, 'ef14.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    if rc != 0 or not c or c['ef'] != 0:
        bad.append('装填融合 EF14 负例(jcc目标活): rc=%d cnt=%s' % (rc, c))
    print('装填融合 EF14(jcc目标活 拒) 全开=%s' % c)

    EF15 = ('_入口:\n    移动 r0, 7\n    比较 r1, r0\n    为零跳 .Lx\n    加64 r2, r0\n    返回\n.Lx:\n    取帧32 r0, [rbp-16]\n    返回\n')
    src = os.path.join(w, 'ef15.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(EF15)
    o = os.path.join(w, 'ef15.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    if rc != 0 or not c or c['ef'] != 0:
        bad.append('装填融合 EF15 负例(jcc落空活): rc=%d cnt=%s' % (rc, c))
    print('装填融合 EF15(jcc落空活 拒) 全开=%s' % c)

    EF16 = ('_入口:\n    移动 r0, 9\n    存帧64 [rbp-16], r0\n.Lm:\n    取帧32 r0, [rbp-16]\n    返回\n')
    src = os.path.join(w, 'ef16.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(EF16)
    o = os.path.join(w, 'ef16.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    act = active_text(o)
    if rc != 0 or not c or c['ef'] != 1 or '存帧立64 [rbp-16], 9' not in act or '存帧64 [rbp-16], r0' in act or '移动 r0, 9' in act:
        bad.append('装填融合 EF16(存帧立64): rc=%d cnt=%s act=%r' % (rc, c, act))
    ra, _ = run([ASM, o, '-o', os.path.join(w, 'ef16.exe')])
    if ra != 0:
        bad.append('装填融合 EF16: asm_zh 汇编失败 rc=%d' % ra)
    print('装填融合 EF16(存帧立64) 全开=%s' % c)

    EF17 = ('_入口:\n    移动 r0, 9\n    存帧64 [rbp-16], r0\n.Lm:\n    加64 r1, r0\n    返回\n')
    src = os.path.join(w, 'ef17.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(EF17)
    o = os.path.join(w, 'ef17.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    if rc != 0 or not c or c['ef'] != 0:
        bad.append('装填融合 EF17 负例(存帧64 后活): rc=%d cnt=%s' % (rc, c))
    ra, _ = run([ASM, o, '-o', os.path.join(w, 'ef17.exe')])
    if ra != 0:
        bad.append('装填融合 EF17 负例: asm_zh 失败 rc=%d' % ra)
    print('装填融合 EF17(存帧64 后活 拒) 全开=%s' % c)

    EF_NEGS = [
        ('rX活不折',
         '_入口:\n    移动 r0, 48\n    减 r3, r0\n    加64 r0, r3\n    返回\n'),
        ('K超127不折',
         '_入口:\n    移动 r0, 200\n    减 r3, r0\n    取帧32 r0, [rbp-8]\n    返回\n'),
        ('控制流阻断',
         '_入口:\n    移动 r0, 48\n    减 r3, r0\n    跳转 .Lx\n.Lx:\n    加64 r4, r0\n    返回\n'),
        ('rD同rX不折',
         '_入口:\n    移动 r0, 48\n    减 r0, r0\n    返回\n'),
        ('中间标号不折',
         '_入口:\n    移动 r0, 48\n.Lm:\n    减 r3, r0\n    取帧32 r0, [rbp-8]\n    返回\n'),
    ]
    for nm, body in EF_NEGS:
        src = os.path.join(w, 'efn.asm')
        io.open(src, 'w', encoding='utf-8', newline='\n').write(body)
        o = os.path.join(w, 'efn.asm.out')
        rc, out = run([opt, src, '-o', o, '--peep-only'])
        c = counts(out)
        if rc != 0 or not c or c['ef'] != 0:
            bad.append('装填融合 负例(%s): rc=%d cnt=%s' % (nm, rc, c))
        ra, _ = run([ASM, o, '-o', os.path.join(w, 'efn.exe')])
        if ra != 0:
            bad.append('装填融合 负例(%s): asm_zh 失败 rc=%d' % (nm, ra))
    print('装填融合负例 5 项 ef=0')

    # ===== Gate 6.25：窥栈对消融 / 符扩移合并（pp，--no-pp）专项 =====
    PP1 = ('_入口:\n    弹栈 r0\n    压栈 r0\n    取帧32 r0, [rbp-8]\n    返回\n')
    src = os.path.join(w, 'pp1.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(PP1)
    o = os.path.join(w, 'pp1.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    act = active_text(o)
    if rc != 0 or not c or c['pp'] != 1 or '弹栈 r0' in act or '压栈 r0' in act or '取帧32 r0, [rbp-8]' not in act:
        bad.append('窥栈符扩 PP1(窥栈对): rc=%d cnt=%s act=%r' % (rc, c, act))
    ra, _ = run([ASM, o, '-o', os.path.join(w, 'pp1.exe')])
    if ra != 0:
        bad.append('窥栈符扩 PP1: asm_zh 汇编失败 rc=%d' % ra)
    o_off = os.path.join(w, 'pp1.nopp.asm')
    rc_off, out_off = run([opt, src, '-o', o_off, '--peep-only', '--no-pp'])
    c2 = counts(out_off)
    if rc_off != 0 or not c2 or c2['pp'] != 0 or '弹栈 r0' not in active_text(o_off):
        bad.append('窥栈符扩 PP1: --no-pp 隔离失败 rc=%d cnt=%s' % (rc_off, c2))
    print('窥栈符扩 PP1(窥栈对) 全开=%s 关pp=%s' % (c, c2))

    PP2 = ('_入口:\n    符号扩展 r0, r0\n    移64 r3, r0\n    加64 r4, r3\n    取帧64 r0, [rbp-8]\n    返回\n')
    src = os.path.join(w, 'pp2.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(PP2)
    o = os.path.join(w, 'pp2.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    act = active_text(o)
    if rc != 0 or not c or c['pp'] != 1 or '符号扩展 r3, r0' not in act or '移64 r3, r0' in act or '符号扩展 r0, r0' in act:
        bad.append('窥栈符扩 PP2(符扩移合并): rc=%d cnt=%s act=%r' % (rc, c, act))
    ra, _ = run([ASM, o, '-o', os.path.join(w, 'pp2.exe')])
    if ra != 0:
        bad.append('窥栈符扩 PP2: asm_zh 汇编失败 rc=%d' % ra)
    print('窥栈符扩 PP2(符扩移合并) 全开=%s' % c)

    PP_NEGS = [
        ('窥栈对rX活',
         '_入口:\n    弹栈 r0\n    压栈 r0\n    加64 r1, r0\n    返回\n'),
        ('符扩合并rX活',
         '_入口:\n    符号扩展 r0, r0\n    移64 r3, r0\n    加64 r4, r0\n    加64 r5, r3\n    返回\n'),
        ('符扩合并rD同rX',
         '_入口:\n    符号扩展 r0, r0\n    移64 r0, r0\n    取帧64 r0, [rbp-8]\n    返回\n'),
        ('窥栈对rsp拒',
         '_入口:\n    弹栈 r4\n    压栈 r4\n    取帧32 r0, [rbp-8]\n    返回\n'),
        ('中间标号拒',
         '_入口:\n    符号扩展 r0, r0\n.Lpp:\n    移64 r3, r0\n    加64 r4, r3\n    取帧64 r0, [rbp-8]\n    返回\n'),
    ]
    for nm, body in PP_NEGS:
        src = os.path.join(w, 'ppn.asm')
        io.open(src, 'w', encoding='utf-8', newline='\n').write(body)
        o = os.path.join(w, 'ppn.asm.out')
        rc, out = run([opt, src, '-o', o, '--peep-only'])
        c = counts(out)
        if rc != 0 or not c or c['pp'] != 0:
            bad.append('窥栈符扩 负例(%s): rc=%d cnt=%s' % (nm, rc, c))
        ra, _ = run([ASM, o, '-o', os.path.join(w, 'ppn.exe')])
        if ra != 0:
            bad.append('窥栈符扩 负例(%s): asm_zh 失败 rc=%d' % (nm, ra))
    print('窥栈符扩负例 5 项 pp=0')

    # ===== Gate 6.31：比较分支融合（⑪，--no-11）非零跳 / 置高·置高等 / r0活直跳 =====
    def br_body(setn='置等', jcc='非零跳', after='', movk='5'):
        return ('_入口:\n'
                '    取帧32 r2, [rbp-8]\n'
                '    压栈 r2\n'
                '    移动 r0, ' + movk + '\n'
                '    弹栈 r3\n'
                '    比较 r3, r0\n'
                '    ' + setn + ' al\n'
                '    零扩展 eax, al\n'
                '    测试 r0, r0\n'
                '    ' + jcc + ' .Lout\n'
                + after +
                '    移动 r0, 0\n'
                '    跳转 .Lend\n'
                '.Lout:\n'
                '    移动 r0, 1\n'
                '.Lend:\n'
                '    加64 r1, r0\n'
                '    返回\n')
    BR1 = br_body('置等', '非零跳')
    src = os.path.join(w, 'br1.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(BR1)
    o = os.path.join(w, 'br1.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    act = active_text(o)
    if (rc != 0 or '比较32 r2, 5' not in act or '移64 r3, r2' not in act or '置等 al' not in act
            or '零扩展 eax, al' not in act or '为零跳 .Lout' not in act or '测试 r0, r0' in act
            or '非零跳 .Lout' in act or '比较 r3, r0' in act or '压栈 r2' in act):
        bad.append('比较分支融合 BR1(非零跳 直跳): rc=%d act=%r' % (rc, act))
    ra, _ = run([ASM, o, '-o', os.path.join(w, 'br1.exe')])
    if ra != 0:
        bad.append('比较分支融合 BR1: asm_zh 汇编失败 rc=%d' % ra)
    o_off = os.path.join(w, 'br1.no11.asm')
    rc_off, out_off = run([opt, src, '-o', o_off, '--peep-only', '--no-11'])
    act_off = active_text(o_off)
    if rc_off != 0 or '比较32 r2, 5' in act_off or '比较 r3, r0' not in act_off:
        bad.append('比较分支融合 BR1: --no-11 隔离失败 rc=%d act=%r' % (rc_off, act_off))
    print('比较分支融合 BR1(非零跳 直跳) 全开命中 关11回退')
    # r0 活（后继先读 r0）：保留 置等/零扩展 物化，仍直跳（不再留 测试/原 jcc）
    BR2 = br_body('置等', '非零跳', after='    加64 r1, r0\n')
    src = os.path.join(w, 'br2.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(BR2)
    o = os.path.join(w, 'br2.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    act = active_text(o)
    if (rc != 0 or '比较32 r2, 5' not in act or '置等 al' not in act or '零扩展 eax, al' not in act
            or '为零跳 .Lout' not in act or '测试 r0, r0' in act or '非零跳 .Lout' in act
            or '加64 r1, r0' not in act):
        bad.append('比较分支融合 BR2(r0活 直跳): rc=%d act=%r' % (rc, act))
    ra, _ = run([ASM, o, '-o', os.path.join(w, 'br2.exe')])
    if ra != 0:
        bad.append('比较分支融合 BR2: asm_zh 汇编失败 rc=%d' % ra)
    print('比较分支融合 BR2(r0活 直跳) 全开命中')
    BR_MAP = [
        ('置高', '为零跳', '低于等跳'),
        ('置高', '非零跳', '高于跳'),
        ('置高等', '为零跳', '低于跳'),
        ('置高等', '非零跳', '高于等跳'),
    ]
    for setn, jcc, want in BR_MAP:
        body = br_body(setn, jcc)
        src = os.path.join(w, 'brm.asm')
        io.open(src, 'w', encoding='utf-8', newline='\n').write(body)
        o = os.path.join(w, 'brm.all.asm')
        rc, out = run([opt, src, '-o', o, '--peep-only'])
        act = active_text(o)
        if (rc != 0 or '比较32 r2, 5' not in act or '移64 r3, r2' not in act
                or setn not in act or '零扩展 eax, al' not in act or (want + ' .Lout') not in act
                or '测试 r0, r0' in act or '比较 r3, r0' in act):
            bad.append('比较分支融合 BR_MAP(%s/%s -> %s): rc=%d act=%r' % (setn, jcc, want, rc, act))
        ra, _ = run([ASM, o, '-o', os.path.join(w, 'brm.exe')])
        if ra != 0:
            bad.append('比较分支融合 BR_MAP(%s/%s): asm_zh 汇编失败 rc=%d' % (setn, jcc, ra))
    print('比较分支融合 置高/置高等 正逆表 4 项 全开命中')
    BR_NEGS = [
        ('K非立即', br_body('置等', '非零跳', movk='r4')),
        ('jcc无条件', br_body('置等', '跳转')),
        ('弹栈目的r0', ('_入口:\n    取帧32 r2, [rbp-8]\n    压栈 r2\n    移动 r0, 5\n    弹栈 r0\n'
                        '    比较 r0, r0\n    置等 al\n    零扩展 eax, al\n    测试 r0, r0\n    非零跳 .Lout\n'
                        '    移动 r0, 0\n    跳转 .Lend\n.Lout:\n    移动 r0, 1\n.Lend:\n    返回\n')),
    ]
    for nm, body in BR_NEGS:
        src = os.path.join(w, 'brn.asm')
        io.open(src, 'w', encoding='utf-8', newline='\n').write(body)
        o = os.path.join(w, 'brn.asm.out')
        rc, out = run([opt, src, '-o', o, '--peep-only'])
        act = active_text(o)
        if rc != 0 or '比较32 r2' in act:
            bad.append('比较分支融合 负例(%s): rc=%d act=%r' % (nm, rc, act))
        ra, _ = run([ASM, o, '-o', os.path.join(w, 'brn.exe')])
        if ra != 0:
            bad.append('比较分支融合 负例(%s): asm_zh 失败 rc=%d' % (nm, ra))
    print('比较分支融合负例 3 项 不折')

    # ===== Gate 6.32：载符扩（类41，--no-ls）专项 =====
    LS1 = ('_入口:\n'
           '    取帧32 r0, [rbp-8]\n'
           '    符号扩展 r0, r0\n'
           '    返回\n')
    src = os.path.join(w, 'ls1.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(LS1)
    o = os.path.join(w, 'ls1.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    act = active_text(o)
    if (rc != 0 or not c or c['ls'] != 1 or '取帧符32 r0, [rbp-8]' not in act
            or '取帧32' in act or '符号扩展' in act):
        bad.append('载符扩 LS1(取帧32+符扩): rc=%d cnt=%s act=%r' % (rc, c, act))
    ra, _ = run([ASM, o, '-o', os.path.join(w, 'ls1.exe')])
    if ra != 0:
        bad.append('载符扩 LS1: asm_zh 汇编失败 rc=%d' % ra)
    o_off = os.path.join(w, 'ls1.nols.asm')
    rc_off, out_off = run([opt, src, '-o', o_off, '--peep-only', '--no-ls'])
    c2 = counts(out_off)
    act2 = active_text(o_off)
    if rc_off != 0 or not c2 or c2['ls'] != 0 or '取帧32 r0, [rbp-8]' not in act2 or '符号扩展 r0, r0' not in act2:
        bad.append('载符扩 LS1: --no-ls 隔离失败 rc=%d cnt=%s act=%r' % (rc_off, c2, act2))
    print('载符扩 LS1(取帧32+符扩) 全开=%s 关ls=%s' % (c, c2))
    LS2 = ('_入口:\n'
           '    取静32 eax, [rip+8]\n'
           '    符号扩展 r0, r0\n'
           '    返回\n')
    src = os.path.join(w, 'ls2.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(LS2)
    o = os.path.join(w, 'ls2.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    act = active_text(o)
    if (rc != 0 or not c or c['ls'] != 1 or '取静符32 [rip+8]' not in act
            or '取静32' in act or '符号扩展' in act):
        bad.append('载符扩 LS2(取静32+符扩): rc=%d cnt=%s act=%r' % (rc, c, act))
    ra, _ = run([ASM, o, '-o', os.path.join(w, 'ls2.exe')])
    if ra != 0:
        bad.append('载符扩 LS2: asm_zh 汇编失败 rc=%d' % ra)
    print('载符扩 LS2(取静32+符扩) 全开=%s' % c)
    LS3 = ('_入口:\n'
           '    取帧32 r11, [rbp-8]\n'
           '    取帧64 r0, [rbp-16]\n'
           '    符号扩展 r11, r11\n'
           '    加64 r1, r11\n'
           '    返回\n')
    src = os.path.join(w, 'ls3.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(LS3)
    o = os.path.join(w, 'ls3.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    act = active_text(o)
    if (rc != 0 or not c or c['ls'] != 1 or '取帧符32 r11, [rbp-8]' not in act
            or '取帧64 r0, [rbp-16]' not in act or '符号扩展 r11, r11' in act or '取帧32 r11, [rbp-8]' in act):
        bad.append('载符扩 LS3(跨1条): rc=%d cnt=%s act=%r' % (rc, c, act))
    ra, _ = run([ASM, o, '-o', os.path.join(w, 'ls3.exe')])
    if ra != 0:
        bad.append('载符扩 LS3: asm_zh 汇编失败 rc=%d' % ra)
    o_off = os.path.join(w, 'ls3.nols.asm')
    rc_off, out_off = run([opt, src, '-o', o_off, '--peep-only', '--no-ls'])
    c2 = counts(out_off)
    act2 = active_text(o_off)
    if rc_off != 0 or not c2 or c2['ls'] != 0 or '取帧32 r11, [rbp-8]' not in act2 or '符号扩展 r11, r11' not in act2:
        bad.append('载符扩 LS3: --no-ls 隔离失败 rc=%d cnt=%s act=%r' % (rc_off, c2, act2))
    print('载符扩 LS3(跨1条) 全开=%s 关ls=%s' % (c, c2))
    LS_CNEGS = [
        ('中间引用rD',
         '_入口:\n    取帧32 r11, [rbp-8]\n    加64 r11, r0\n    符号扩展 r11, r11\n    加64 r1, r11\n    返回\n'),
        ('中间控流',
         '_入口:\n    取帧32 r11, [rbp-8]\n    为零跳 .Lx\n    符号扩展 r11, r11\n    加64 r1, r11\n    返回\n.Lx:\n    返回\n'),
    ]
    for nm, body in LS_CNEGS:
        src = os.path.join(w, 'lscn.asm')
        io.open(src, 'w', encoding='utf-8', newline='\n').write(body)
        o = os.path.join(w, 'lscn.asm.out')
        rc, out = run([opt, src, '-o', o, '--peep-only'])
        c = counts(out)
        if rc != 0 or not c or c['ls'] != 0:
            bad.append('载符扩 跨行负例(%s): rc=%d cnt=%s' % (nm, rc, c))
        ra, _ = run([ASM, o, '-o', os.path.join(w, 'lscn.exe')])
        if ra != 0:
            bad.append('载符扩 跨行负例(%s): asm_zh 失败 rc=%d' % (nm, ra))
    print('载符扩跨行负例 2 项 ls=0')
    LS_NEGS = [
        ('不同寄存器',
         '_入口:\n    取帧32 r0, [rbp-8]\n    符号扩展 r3, r3\n    返回\n'),
        ('非符号扩展',
         '_入口:\n    取帧32 r0, [rbp-8]\n    零扩展 eax, al\n    返回\n'),
        ('目的rsp拒',
         '_入口:\n    取帧32 r4, [rbp-8]\n    符号扩展 r4, r4\n    返回\n'),
        ('静态源非r0',
         '_入口:\n    取静32 eax, [rip+8]\n    符号扩展 r3, r0\n    返回\n'),
    ]
    for nm, body in LS_NEGS:
        src = os.path.join(w, 'lsn.asm')
        io.open(src, 'w', encoding='utf-8', newline='\n').write(body)
        o = os.path.join(w, 'lsn.asm.out')
        rc, out = run([opt, src, '-o', o, '--peep-only'])
        c = counts(out)
        if rc != 0 or not c or c['ls'] != 0:
            bad.append('载符扩 负例(%s): rc=%d cnt=%s' % (nm, rc, c))
        ra, _ = run([ASM, o, '-o', os.path.join(w, 'lsn.exe')])
        if ra != 0:
            bad.append('载符扩 负例(%s): asm_zh 失败 rc=%d' % (nm, ra))
    print('载符扩负例 4 项 ls=0')
    # C 探针端到端：本地/全局 负 int -> long long，peep 链命中 取帧符32/取静符32 且输出与默认直编一致
    ls_c = os.path.join(w, 'lsprobe.c')
    io.open(ls_c, 'w', encoding='utf-8', newline='\n').write(
        '#include <stdio.h>\n'
        'int g = -12345;\n'
        'long long f(int x) { return (long long)x; }\n'
        'int main(void) {\n'
        '  int a = -7;\n'
        '  long long r = (long long)a + (long long)g + f(-9);\n'
        '  printf("%lld\\n", r);\n'
        '  return 0;\n'
        '}\n')
    lsoff = os.path.join(w, 'lsprobe_off.exe')
    rc, out = run([cc, ls_c, '-o', lsoff], w)
    ok_off = False
    if rc == 0:
        rr = subprocess.run([lsoff], capture_output=True, timeout=60)
        ok_off = (rr.returncode == 0 and (rr.stdout or b'').decode('utf-8', 'replace').strip() == '-12361')
    ls_raw = os.path.join(w, 'lsprobe_s.asm')
    _env3 = dict(os.environ); _env3['QCC_NO_DCE'] = '1'
    rc2, out2 = run([cc, ls_c, '-S', '--no-meta', '-o', ls_raw], w, env=_env3)
    ls_txt = ls_raw + '.asm'
    ls_opt = os.path.join(w, 'lsprobe.opt.asm')
    ls_exe = os.path.join(w, 'lsprobe_peep.exe')
    if not ok_off or rc2 != 0 or not os.path.exists(ls_txt):
        bad.append('载符扩 C 探针: 默认/探测失败 ok_off=%s rc2=%d' % (ok_off, rc2))
    else:
        rc3, out3 = run([opt, ls_txt, '-o', ls_opt, '--peep-only'])
        ra, _ = run([ASM, ls_opt, '-o', ls_exe]) if rc3 == 0 else (1, b'')
        if rc3 != 0 or ra != 0:
            bad.append('载符扩 C 探针: peep 链编译/汇编失败 rc=%d ra=%d' % (rc3, ra))
        else:
            act_ls = active_text(ls_opt)
            c_ls = counts(out3)
            rr = subprocess.run([ls_exe], capture_output=True, timeout=60)
            so = (rr.stdout or b'').decode('utf-8', 'replace').strip()
            if (rr.returncode != 0 or so != '-12361' or '取帧符32' not in act_ls
                    or '取静符32' not in act_ls or not c_ls or c_ls['mf'] <= 0 or c_ls['fm'] <= 0):
                bad.append('载符扩/移符折/载移折 C 探针: 运行/命中失败 rc=%s out=%r has帧=%s has静=%s mf=%s fm=%s' % (
                    rr.returncode, so, '取帧符32' in act_ls, '取静符32' in act_ls, c_ls.get('mf') if c_ls else None, c_ls.get('fm') if c_ls else None))
            else:
                print('载符扩/移符折/载移折 C 探针: off=-12361 peep=-12361 取帧符32/取静符32/移符折/载移折 命中')

    # ===== Gate 6.33：移符折（类42，--no-mf）专项 =====
    MF1 = ('_入口:\n'
           '    移32 r0, r3\n'
           '    符号扩展 r0, r0\n'
           '    返回\n')
    src = os.path.join(w, 'mf1.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(MF1)
    o = os.path.join(w, 'mf1.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    act = active_text(o)
    if (rc != 0 or not c or c['mf'] != 1 or '符号扩展 r0, r3' not in act
            or '移32 r0, r3' in act or '符号扩展 r0, r0' in act):
        bad.append('移符折 MF1(相邻): rc=%d cnt=%s act=%r' % (rc, c, act))
    ra, _ = run([ASM, o, '-o', os.path.join(w, 'mf1.exe')])
    if ra != 0:
        bad.append('移符折 MF1: asm_zh 汇编失败 rc=%d' % ra)
    print('移符折 MF1(相邻) 全开=%s' % c)
    MF2 = ('_入口:\n'
           '    移32 r11, r0\n'
           '    取帧64 r0, [rbp-16]\n'
           '    符号扩展 r11, r11\n'
           '    加64 r1, r11\n'
           '    返回\n')
    src = os.path.join(w, 'mf2.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(MF2)
    o = os.path.join(w, 'mf2.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    act = active_text(o)
    if (rc != 0 or not c or c['mf'] != 1 or '符号扩展 r11, r0' not in act
            or '取帧64 r0, [rbp-16]' not in act or '移32 r11, r0' in act
            or '符号扩展 r11, r11' in act):
        bad.append('移符折 MF2(跨1条): rc=%d cnt=%s act=%r' % (rc, c, act))
    ra, _ = run([ASM, o, '-o', os.path.join(w, 'mf2.exe')])
    if ra != 0:
        bad.append('移符折 MF2: asm_zh 汇编失败 rc=%d' % ra)
    o_off = os.path.join(w, 'mf2.nomf.asm')
    rc_off, out_off = run([opt, src, '-o', o_off, '--peep-only', '--no-mf'])
    c2 = counts(out_off)
    act2 = active_text(o_off)
    if rc_off != 0 or not c2 or c2['mf'] != 0 or '移32 r11, r0' not in act2 or '符号扩展 r11, r11' not in act2:
        bad.append('移符折 MF2: --no-mf 隔离失败 rc=%d cnt=%s act=%r' % (rc_off, c2, act2))
    print('移符折 MF2(跨1条) 全开=%s 关mf=%s' % (c, c2))
    MF_NEGS = [
        ('中间引用rD',
         '_入口:\n    移32 r11, r0\n    加64 r11, r1\n    符号扩展 r11, r11\n    加64 r2, r11\n    返回\n'),
        ('中间控流',
         '_入口:\n    移32 r11, r0\n    为零跳 .Lx\n    符号扩展 r11, r11\n    加64 r1, r11\n    返回\n.Lx:\n    返回\n'),
        ('中间标号',
         '_入口:\n    移32 r11, r0\n.Lx:\n    符号扩展 r11, r11\n    加64 r1, r11\n    返回\n'),
        ('目的rsp拒',
         '_入口:\n    移32 r4, r0\n    符号扩展 r4, r4\n    返回\n'),
        ('异寄末行',
         '_入口:\n    移32 r11, r0\n    取帧64 r0, [rbp-16]\n    符号扩展 r3, r3\n    加64 r1, r3\n    返回\n'),
    ]
    for nm, body in MF_NEGS:
        src = os.path.join(w, 'mfn.asm')
        io.open(src, 'w', encoding='utf-8', newline='\n').write(body)
        o = os.path.join(w, 'mfn.asm.out')
        rc, out = run([opt, src, '-o', o, '--peep-only'])
        c = counts(out)
        if rc != 0 or not c or c['mf'] != 0:
            bad.append('移符折 负例(%s): rc=%d cnt=%s' % (nm, rc, c))
        ra, _ = run([ASM, o, '-o', os.path.join(w, 'mfn.exe')])
        if ra != 0:
            bad.append('移符折 负例(%s): asm_zh 失败 rc=%d' % (nm, ra))
    print('移符折负例 5 项 mf=0')
    # ===== Gate 6.37：移符折 虚拟替换体感知（类42 同行 --no-mf）=====
    MFA = ('_入口:\n'
           '.Lp:\n'
           '    存帧32 [rbp-8], r1\n'
           '.Lb:\n'
           '    取帧32 r0, [rbp-8]\n'
           '    符号扩展 r0, r0\n'
           '    加64 r2, r0\n'
           '    返回\n')
    src = os.path.join(w, 'mfa.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(MFA)
    o = os.path.join(w, 'mfa.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    act = active_text(o)
    if (rc != 0 or not c or c['mf'] != 1 or '符号扩展 r0, r1' not in act
            or '移32 r0, r1' in act or '符号扩展 r0, r0' in act):
        bad.append('移符折 MFA(行动作==2 虚拟): rc=%d cnt=%s act=%r' % (rc, c, act))
    ra, _ = run([ASM, o, '-o', os.path.join(w, 'mfa.exe')])
    if ra != 0:
        bad.append('移符折 MFA: asm_zh 汇编失败 rc=%d' % ra)
    o_off = os.path.join(w, 'mfa.nomf.asm')
    rc_off, out_off = run([opt, src, '-o', o_off, '--peep-only', '--no-mf'])
    c2 = counts(out_off)
    act2 = active_text(o_off)
    if rc_off != 0 or not c2 or c2['mf'] != 0 or '移32 r0, r1' not in act2 or '符号扩展 r0, r0' not in act2:
        bad.append('移符折 MFA: --no-mf 隔离失败 rc=%d cnt=%s act=%r' % (rc_off, c2, act2))
    print('移符折 MFA(行动作==2 虚拟) 全开=%s 关mf=%s' % (c, c2))
    MFB = ('_入口:\n'
           '    取帧32 r0, [rbp-8]\n'
           '    取帧32 r1, [rbp-8]\n'
           '    符号扩展 r1, r1\n'
           '    加64 r2, r1\n'
           '    返回\n')
    src = os.path.join(w, 'mfb.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(MFB)
    o = os.path.join(w, 'mfb.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    act = active_text(o)
    if (rc != 0 or not c or c['mf'] != 1 or '符号扩展 r1, r0' not in act
            or '移32 r1, r0' in act or '符号扩展 r1, r1' in act):
        bad.append('移符折 MFB(中文 虚拟): rc=%d cnt=%s act=%r' % (rc, c, act))
    ra, _ = run([ASM, o, '-o', os.path.join(w, 'mfb.exe')])
    if ra != 0:
        bad.append('移符折 MFB: asm_zh 汇编失败 rc=%d' % ra)
    o_off = os.path.join(w, 'mfb.nomf.asm')
    rc_off, out_off = run([opt, src, '-o', o_off, '--peep-only', '--no-mf'])
    c2 = counts(out_off)
    act2 = active_text(o_off)
    if rc_off != 0 or not c2 or c2['mf'] != 0 or '移32 r1, r0' not in act2 or '符号扩展 r1, r1' not in act2:
        bad.append('移符折 MFB: --no-mf 隔离失败 rc=%d cnt=%s act=%r' % (rc_off, c2, act2))
    print('移符折 MFB(中文 虚拟) 全开=%s 关mf=%s' % (c, c2))
    MFV_NEGS = [
        ('虚拟中间引用rD',
         '_入口:\n.Lp:\n    存帧32 [rbp-8], r1\n.Lb:\n    取帧32 r0, [rbp-8]\n    加64 r0, r2\n    符号扩展 r0, r0\n    加64 r2, r0\n    返回\n'),
        ('虚拟目的rsp拒',
         '_入口:\n.Lp:\n    存帧32 [rbp-8], r1\n.Lb:\n    取帧32 r4, [rbp-8]\n    符号扩展 r4, r4\n    返回\n'),
    ]
    for nm, body in MFV_NEGS:
        src = os.path.join(w, 'mfvn.asm')
        io.open(src, 'w', encoding='utf-8', newline='\n').write(body)
        o = os.path.join(w, 'mfvn.asm.out')
        rc, out = run([opt, src, '-o', o, '--peep-only'])
        c = counts(out)
        if rc != 0 or not c or c['mf'] != 0:
            bad.append('移符折 虚拟负例(%s): rc=%d cnt=%s' % (nm, rc, c))
        ra, _ = run([ASM, o, '-o', os.path.join(w, 'mfvn.exe')])
        if ra != 0:
            bad.append('移符折 虚拟负例(%s): asm_zh 失败 rc=%d' % (nm, ra))
    print('移符折虚拟负例 2 项 mf=0')
    # ===== Gate 6.38：符扩移合并 3 行融合（类40/类42，--no-pp 同关）=====
    PP3A = ('_入口:\n'
            '    移32 r0, r3\n'
            '    符号扩展 r0, r0\n'
            '    移64 r11, r0\n'
            '    加64 r12, r11\n'
            '    取帧64 r0, [rbp-8]\n'
            '    返回\n')
    src = os.path.join(w, 'pp3a.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(PP3A)
    o = os.path.join(w, 'pp3a.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    act = active_text(o)
    if (rc != 0 or not c or c['pp'] != 1 or c['mf'] != 1 or '符号扩展 r11, r3' not in act
            or '移64 r11, r0' in act or '符号扩展 r0, r0' in act):
        bad.append('符扩移合并 PP3A(文本 3 行融合): rc=%d cnt=%s act=%r' % (rc, c, act))
    ra, _ = run([ASM, o, '-o', os.path.join(w, 'pp3a.exe')])
    if ra != 0:
        bad.append('符扩移合并 PP3A: asm_zh 汇编失败 rc=%d' % ra)
    o_off = os.path.join(w, 'pp3a.nopp.asm')
    rc_off, out_off = run([opt, src, '-o', o_off, '--peep-only', '--no-pp'])
    c2 = counts(out_off)
    act2 = active_text(o_off)
    if (rc_off != 0 or not c2 or c2['pp'] != 0 or '符号扩展 r0, r3' not in act2
            or '移64 r11, r0' not in act2):
        bad.append('符扩移合并 PP3A: --no-pp 隔离失败 rc=%d cnt=%s act=%r' % (rc_off, c2, act2))
    print('符扩移合并 PP3A(文本 3 行融合) 全开=%s 关pp=%s' % (c, c2))
    PP3B = ('_入口:\n'
            '    移32 r0, r3\n'
            '    符号扩展 r0, r0\n'
            '    移64 r11, r0\n'
            '    加64 r12, r0\n'
            '    返回\n')
    src = os.path.join(w, 'pp3b.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(PP3B)
    o = os.path.join(w, 'pp3b.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    act = active_text(o)
    if rc != 0 or not c or c['pp'] != 0 or c['mf'] != 1:
        bad.append('符扩移合并 PP3B(rD 未死 负例): rc=%d cnt=%s act=%r' % (rc, c, act))
    ra, _ = run([ASM, o, '-o', os.path.join(w, 'pp3b.exe')])
    if ra != 0:
        bad.append('符扩移合并 PP3B: asm_zh 汇编失败 rc=%d' % ra)
    print('符扩移合并 PP3B(rD 未死) 全开=%s' % c)
    PP3C = ('_入口:\n'
            '    取帧32 r0, [rbp-8]\n'
            '    取帧32 r1, [rbp-8]\n'
            '    符号扩展 r1, r1\n'
            '    移64 r11, r1\n'
            '    加64 r12, r11\n'
            '    取帧64 r1, [rbp-16]\n'
            '    返回\n')
    src = os.path.join(w, 'pp3c.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(PP3C)
    o = os.path.join(w, 'pp3c.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    act = active_text(o)
    if (rc != 0 or not c or c['pp'] != 1 or c['mf'] != 1 or '符号扩展 r11, r0' not in act
            or '移64 r11, r1' in act):
        bad.append('符扩移合并 PP3C(虚拟 3 行融合): rc=%d cnt=%s act=%r' % (rc, c, act))
    ra, _ = run([ASM, o, '-o', os.path.join(w, 'pp3c.exe')])
    if ra != 0:
        bad.append('符扩移合并 PP3C: asm_zh 汇编失败 rc=%d' % ra)
    print('符扩移合并 PP3C(虚拟 3 行融合) 全开=%s' % c)
    PP3D = ('_入口:\n'
            '    移32 r0, r3\n'
            '    符号扩展 r0, r0\n'
            '    移64 r4, r0\n'
            '    加64 r12, r3\n'
            '    取帧64 r0, [rbp-8]\n'
            '    返回\n')
    src = os.path.join(w, 'pp3d.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(PP3D)
    o = os.path.join(w, 'pp3d.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    if rc != 0 or not c or c['pp'] != 0 or c['mf'] != 1:
        bad.append('符扩移合并 PP3D(rE=rsp 拒): rc=%d cnt=%s' % (rc, c))
    ra, _ = run([ASM, o, '-o', os.path.join(w, 'pp3d.exe')])
    if ra != 0:
        bad.append('符扩移合并 PP3D: asm_zh 汇编失败 rc=%d' % ra)
    print('符扩移合并负例 2 项 pp=0')

    # ===== Gate 6.35：载移折（类43，--no-fm）专项 =====
    FM1 = ('_入口:\n'
           '    取帧32 r0, [rbp-8]\n'
           '    移32 r3, r0\n'
           '    取帧32 r0, [rbp-16]\n'
           '    加64 r0, r3\n'
           '    返回\n')
    src = os.path.join(w, 'fm1.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(FM1)
    o = os.path.join(w, 'fm1.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    act = active_text(o)
    if (rc != 0 or not c or c['fm'] != 1 or '取帧32 r3, [rbp-8]' not in act
            or '移32 r3, r0' in act or '取帧32 r0, [rbp-8]' in act):
        bad.append('载移折 FM1(取帧32+移32): rc=%d cnt=%s act=%r' % (rc, c, act))
    ra, _ = run([ASM, o, '-o', os.path.join(w, 'fm1.exe')])
    if ra != 0:
        bad.append('载移折 FM1: asm_zh 汇编失败 rc=%d' % ra)
    o_off = os.path.join(w, 'fm1.nofm.asm')
    rc_off, out_off = run([opt, src, '-o', o_off, '--peep-only', '--no-fm'])
    c2 = counts(out_off)
    act2 = active_text(o_off)
    if rc_off != 0 or not c2 or c2['fm'] != 0 or '取帧32 r0, [rbp-8]' not in act2 or '移32 r3, r0' not in act2:
        bad.append('载移折 FM1: --no-fm 隔离失败 rc=%d cnt=%s act=%r' % (rc_off, c2, act2))
    print('载移折 FM1(取帧32+移32) 全开=%s 关fm=%s' % (c, c2))
    FM2 = ('_入口:\n'
           '    取帧64 r0, [rbp-16]\n'
           '    移64 r3, r0\n'
           '    取帧64 r0, [rbp-24]\n'
           '    加64 r0, r3\n'
           '    返回\n')
    src = os.path.join(w, 'fm2.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(FM2)
    o = os.path.join(w, 'fm2.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    act = active_text(o)
    if (rc != 0 or not c or c['fm'] != 1 or '取帧64 r3, [rbp-16]' not in act
            or '移64 r3, r0' in act or '取帧64 r0, [rbp-16]' in act):
        bad.append('载移折 FM2(取帧64+移64): rc=%d cnt=%s act=%r' % (rc, c, act))
    ra, _ = run([ASM, o, '-o', os.path.join(w, 'fm2.exe')])
    if ra != 0:
        bad.append('载移折 FM2: asm_zh 汇编失败 rc=%d' % ra)
    print('载移折 FM2(取帧64+移64) 全开=%s' % c)
    FM_NEGS = [
        ('源后活',
         '_入口:\n    取帧32 r0, [rbp-8]\n    移32 r3, r0\n    加64 r0, r3\n    返回\n'),
        ('宽不符',
         '_入口:\n    取帧符32 r0, [rbp-8]\n    移32 r3, r0\n    取帧32 r0, [rbp-16]\n    加64 r0, r3\n    返回\n'),
        ('目的rsp拒',
         '_入口:\n    取帧32 r0, [rbp-8]\n    移32 r4, r0\n    取帧32 r0, [rbp-16]\n    返回\n'),
        ('源非载寄',
         '_入口:\n    取帧32 r0, [rbp-8]\n    移32 r3, r8\n    取帧32 r0, [rbp-16]\n    加64 r0, r3\n    返回\n'),
    ]
    for nm, body in FM_NEGS:
        src = os.path.join(w, 'fmn.asm')
        io.open(src, 'w', encoding='utf-8', newline='\n').write(body)
        o = os.path.join(w, 'fmn.asm.out')
        rc, out = run([opt, src, '-o', o, '--peep-only'])
        c = counts(out)
        if rc != 0 or not c or c['fm'] != 0:
            bad.append('载移折 负例(%s): rc=%d cnt=%s' % (nm, rc, c))
        ra, _ = run([ASM, o, '-o', os.path.join(w, 'fmn.exe')])
        if ra != 0:
            bad.append('载移折 负例(%s): asm_zh 失败 rc=%d' % (nm, ra))
    print('载移折负例 4 项 fm=0')
    # ===== Gate 6.39：载移折 取帧符32 变体 + 载符扩 lookahead（类43/类41，--no-fm 同关）=====
    FM3 = ('_入口:\n'
           '    取帧符32 r0, [rbp-8]\n'
           '    移64 r3, r0\n'
           '    取帧64 r0, [rbp-16]\n'
           '    加64 r0, r3\n'
           '    返回\n')
    src = os.path.join(w, 'fm3.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(FM3)
    o = os.path.join(w, 'fm3.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    act = active_text(o)
    if (rc != 0 or not c or c['fm'] != 1 or '取帧符32 r3, [rbp-8]' not in act
            or '移64 r3, r0' in act or '取帧符32 r0, [rbp-8]' in act):
        bad.append('载移折 FM3(取帧符32+移64): rc=%d cnt=%s act=%r' % (rc, c, act))
    ra, _ = run([ASM, o, '-o', os.path.join(w, 'fm3.exe')])
    if ra != 0:
        bad.append('载移折 FM3: asm_zh 汇编失败 rc=%d' % ra)
    o_off = os.path.join(w, 'fm3.nofm.asm')
    rc_off, out_off = run([opt, src, '-o', o_off, '--peep-only', '--no-fm'])
    c2 = counts(out_off)
    act2 = active_text(o_off)
    if rc_off != 0 or not c2 or c2['fm'] != 0 or '移64 r3, r0' not in act2:
        bad.append('载移折 FM3: --no-fm 隔离失败 rc=%d cnt=%s act=%r' % (rc_off, c2, act2))
    print('载移折 FM3(取帧符32+移64) 全开=%s 关fm=%s' % (c, c2))
    FM4 = ('_入口:\n'
           '    取帧32 r0, [rbp-8]\n'
           '    符号扩展 r0, r0\n'
           '    移64 r3, r0\n'
           '    取帧64 r0, [rbp-16]\n'
           '    加64 r0, r3\n'
           '    返回\n')
    src = os.path.join(w, 'fm4.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(FM4)
    o = os.path.join(w, 'fm4.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    act = active_text(o)
    if (rc != 0 or not c or c['ls'] != 1 or c['fm'] != 1 or '取帧符32 r3, [rbp-8]' not in act
            or '移64 r3, r0' in act or '符号扩展 r0, r0' in act):
        bad.append('载移折 FM4(载符扩+移64 lookahead): rc=%d cnt=%s act=%r' % (rc, c, act))
    ra, _ = run([ASM, o, '-o', os.path.join(w, 'fm4.exe')])
    if ra != 0:
        bad.append('载移折 FM4: asm_zh 汇编失败 rc=%d' % ra)
    o_off = os.path.join(w, 'fm4.nofm.asm')
    rc_off, out_off = run([opt, src, '-o', o_off, '--peep-only', '--no-fm'])
    c2 = counts(out_off)
    act2 = active_text(o_off)
    if (rc_off != 0 or not c2 or c2['fm'] != 0 or c2['ls'] != 1 or '取帧符32 r0, [rbp-8]' not in act2
            or '移64 r3, r0' not in act2):
        bad.append('载移折 FM4: --no-fm 隔离失败 rc=%d cnt=%s act=%r' % (rc_off, c2, act2))
    print('载移折 FM4(载符扩+移64 lookahead) 全开=%s 关fm=%s' % (c, c2))
    FM5 = ('_入口:\n'
           '    取帧32 r11, [rbp-8]\n'
           '    取帧64 r0, [rbp-16]\n'
           '    符号扩展 r11, r11\n'
           '    移64 r3, r11\n'
           '    取帧64 r11, [rbp-24]\n'
           '    加64 r0, r3\n'
           '    返回\n')
    src = os.path.join(w, 'fm5.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(FM5)
    o = os.path.join(w, 'fm5.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    act = active_text(o)
    if (rc != 0 or not c or c['ls'] != 1 or c['fm'] != 1 or '取帧符32 r3, [rbp-8]' not in act
            or '移64 r3, r11' in act or '符号扩展 r11, r11' in act):
        bad.append('载移折 FM5(跨行载符扩+移64): rc=%d cnt=%s act=%r' % (rc, c, act))
    ra, _ = run([ASM, o, '-o', os.path.join(w, 'fm5.exe')])
    if ra != 0:
        bad.append('载移折 FM5: asm_zh 汇编失败 rc=%d' % ra)
    print('载移折 FM5(跨行载符扩+移64) 全开=%s' % c)
    FM6 = ('_入口:\n'
           '    取帧32 r0, [rbp-8]\n'
           '    符号扩展 r0, r0\n'
           '    移64 r3, r0\n'
           '    加64 r1, r0\n'
           '    加64 r2, r3\n'
           '    返回\n')
    src = os.path.join(w, 'fm6.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(FM6)
    o = os.path.join(w, 'fm6.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    act = active_text(o)
    if (rc != 0 or not c or c['fm'] != 0 or c['ls'] != 1 or '取帧符32 r0, [rbp-8]' not in act
            or '移64 r3, r0' not in act):
        bad.append('载移折 FM6(rD 未死 负例): rc=%d cnt=%s act=%r' % (rc, c, act))
    ra, _ = run([ASM, o, '-o', os.path.join(w, 'fm6.exe')])
    if ra != 0:
        bad.append('载移折 FM6: asm_zh 汇编失败 rc=%d' % ra)
    print('载移折 FM6(rD 未死 负例) 全开=%s' % c)
    print('载移折 取帧符32 变体 负例 1 项 fm=0')
    # ===== Gate 6.40：载符扩 旋头/旋尾 容忍（类41 同 --no-ls）=====
    LSRO = ('_入口:\n'
            '    移动 r8, 0\n'
            '.Lh:\n'
            '    取帧32 r0, [rbp-8]\n'
            '    符号扩展 r0, r0\n'
            '    比较64 r8, 10\n'
            '    大于等跳 .Lout\n'
            '    加64 r9, 1\n'
            '    加64 r8, 1\n'
            '    跳转 .Lh\n'
            '.Lout:\n'
            '    移动 r0, r9\n'
            '    返回\n')
    src = os.path.join(w, 'lsro.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(LSRO)
    o = os.path.join(w, 'lsro.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    act = active_text(o)
    if (rc != 0 or not c or c['ro'] != 1 or c['ls'] != 1 or '取帧符32 r0, [rbp-8]' not in act
            or '取帧32 r0, [rbp-8]' in act or '符号扩展 r0, r0' in act):
        bad.append('载符扩 旋头容忍 LSRO: rc=%d cnt=%s act=%r' % (rc, c, act))
    ra, _ = run([ASM, o, '-o', os.path.join(w, 'lsro.exe')])
    if ra != 0:
        bad.append('载符扩 旋头容忍 LSRO: asm_zh 汇编失败 rc=%d' % ra)
    o_off = os.path.join(w, 'lsro.nols.asm')
    rc_off, out_off = run([opt, src, '-o', o_off, '--peep-only', '--no-ls'])
    c2 = counts(out_off)
    act2 = active_text(o_off)
    if rc_off != 0 or not c2 or c2['ro'] != 1 or c2['ls'] != 0 or '取帧32 r0, [rbp-8]' not in act2 or '符号扩展 r0, r0' not in act2:
        bad.append('载符扩 旋头容忍 LSRO: --no-ls 隔离失败 rc=%d cnt=%s act=%r' % (rc_off, c2, act2))
    print('载符扩 旋头容忍 LSRO 全开=%s 关ls=%s' % (c, c2))
    print('载符扩 旋头容忍 正例 1 项 ls=1')
    # ===== Gate 6.41：间接调折（类44，--no-ic）=====
    IC1 = ('_入口:\n'
           '    移64 r10, r0\n'
           '    调 r10\n'
           '    移动 r0, 1\n'
           '    返回\n')
    src = os.path.join(w, 'ic1.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(IC1)
    o = os.path.join(w, 'ic1.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    act = active_text(o)
    if (rc != 0 or not c or c['ic'] != 1 or '调64 r0' not in act
            or '移64 r10, r0' in act or '调 r10' in act):
        bad.append('间接调折 IC1: rc=%d cnt=%s act=%r' % (rc, c, act))
    ra, _ = run([ASM, o, '-o', os.path.join(w, 'ic1.exe')])
    if ra != 0:
        bad.append('间接调折 IC1: asm_zh 汇编失败 rc=%d' % ra)
    o_off = os.path.join(w, 'ic1.noic.asm')
    rc_off, out_off = run([opt, src, '-o', o_off, '--peep-only', '--no-ic'])
    c2 = counts(out_off)
    act2 = active_text(o_off)
    if rc_off != 0 or not c2 or c2['ic'] != 0 or '移64 r10, r0' not in act2 or '调 r10' not in act2:
        bad.append('间接调折 IC1: --no-ic 隔离失败 rc=%d cnt=%s act=%r' % (rc_off, c2, act2))
    print('间接调折 IC1 全开=%s 关ic=%s' % (c, c2))
    IC2 = ('_入口:\n'
           '    移64 r10, r4\n'
           '    调 r10\n'
           '    返回\n')
    IC3 = ('_入口:\n'
           '    移64 r11, r0\n'
           '    调 r10\n'
           '    返回\n')
    for nm, body in (('rS=rsp 拒', IC2), ('移目的非r10 拒', IC3)):
        src = os.path.join(w, 'icn.asm')
        io.open(src, 'w', encoding='utf-8', newline='\n').write(body)
        o = os.path.join(w, 'icn.asm.out')
        rc, out = run([opt, src, '-o', o, '--peep-only'])
        c = counts(out)
        if rc != 0 or not c or c['ic'] != 0:
            bad.append('间接调折 负例(%s): rc=%d cnt=%s' % (nm, rc, c))
        ra, _ = run([ASM, o, '-o', os.path.join(w, 'icn.exe')])
        if ra != 0:
            bad.append('间接调折 负例(%s): asm_zh 失败 rc=%d' % (nm, ra))
    print('间接调折负例 2 项 ic=0')
    # ===== Gate 6.42：间接调折 第二步（类44 同 --no-ic）=====
    for icnm, icbody, want in (
        ('IC4', '_入口:\n    取帧64 r0, [rbp-8]\n    移64 r10, r0\n    调 r10\n    移动 r0, 1\n    返回\n', '调帧64 [rbp-8]'),
        ('IC5', '_入口:\n    取静64 rax, [rip+955060]\n    移64 r10, r0\n    调 r10\n    移动 r0, 1\n    返回\n', '调静64 [rip+955060]'),
        ('IC6', '_入口:\n    取64 r0, [r0]\n    移64 r10, r0\n    调 r10\n    移动 r0, 1\n    返回\n', '调64 [r0]'),
    ):
        src = os.path.join(w, icnm.lower() + '.asm')
        io.open(src, 'w', encoding='utf-8', newline='\n').write(icbody)
        o = os.path.join(w, icnm.lower() + '.all.asm')
        rc, out = run([opt, src, '-o', o, '--peep-only'])
        c = counts(out)
        act = active_text(o)
        if (rc != 0 or not c or c['ic'] != 1 or want not in act or '调 r10' in act
                or '移64 r10, r0' in act):
            bad.append('间接调折 %s(第二步): rc=%d cnt=%s act=%r' % (icnm, rc, c, act))
        ra, _ = run([ASM, o, '-o', os.path.join(w, icnm.lower() + '.exe')])
        if ra != 0:
            bad.append('间接调折 %s: asm_zh 汇编失败 rc=%d' % (icnm, ra))
        o_off = os.path.join(w, icnm.lower() + '.noic.asm')
        rc_off, out_off = run([opt, src, '-o', o_off, '--peep-only', '--no-ic'])
        c2 = counts(out_off)
        act2 = active_text(o_off)
        if rc_off != 0 or not c2 or c2['ic'] != 0 or '调 r10' not in act2:
            bad.append('间接调折 %s: --no-ic 隔离失败 rc=%d cnt=%s act=%r' % (icnm, rc_off, c2, act2))
        print('间接调折 %s %s 全开=%s 关ic=%s' % (icnm, want, c, c2))

    # ===== Gate 6.44：压栈折（类45 同 --no-pm）=====
    for pmnm, pmbody, want in (
        ('PM1', '_入口:\n    取帧64 r1, [rbp-8]\n    压栈 r1\n    取帧64 r1, [rbp-16]\n    返回\n', '压帧64 [rbp-8]'),
        ('PM2', '_入口:\n    取静64 rax, [rip+955060]\n    压栈 r0\n    取帧64 r0, [rbp-16]\n    返回\n', '压静64 [rip+955060]'),
        ('PM3', '_入口:\n    取64 r1, [r1]\n    压栈 r1\n    取帧64 r1, [rbp-16]\n    返回\n', '压栈64 [r1]'),
    ):
        src = os.path.join(w, pmnm.lower() + '.asm')
        io.open(src, 'w', encoding='utf-8', newline='\n').write(pmbody)
        o = os.path.join(w, pmnm.lower() + '.all.asm')
        rc, out = run([opt, src, '-o', o, '--peep-only'])
        c = counts(out)
        act = active_text(o)
        if (rc != 0 or not c or c['pm'] != 1 or want not in act
                or '压栈 r1' in act or '压栈 r0' in act):
            bad.append('压栈折 %s: rc=%d cnt=%s act=%r' % (pmnm, rc, c, act))
        ra, _ = run([ASM, o, '-o', os.path.join(w, pmnm.lower() + '.exe')])
        if ra != 0:
            bad.append('压栈折 %s: asm_zh 汇编失败 rc=%d' % (pmnm, ra))
        o_off = os.path.join(w, pmnm.lower() + '.nopm.asm')
        rc_off, out_off = run([opt, src, '-o', o_off, '--peep-only', '--no-pm'])
        c2 = counts(out_off)
        act2 = active_text(o_off)
        if rc_off != 0 or not c2 or c2['pm'] != 0 or '压栈 r' not in act2:
            bad.append('压栈折 %s: --no-pm 隔离失败 rc=%d cnt=%s act=%r' % (pmnm, rc_off, c2, act2))
        print('压栈折 %s %s 全开=%s 关pm=%s' % (pmnm, want, c, c2))
    PMN1 = ('_入口:\n    取帧64 r1, [rbp-8]\n    压栈 r1\n    加64 r1, r2\n    返回\n')
    PMN2 = ('_入口:\n    取帧64 r0, [rbp-8]\n    压栈 r1\n    取帧64 r0, [rbp-16]\n    返回\n')
    for nm, body in (('rD 活 拒', PMN1), ('压栈寄存器不符 拒', PMN2)):
        src = os.path.join(w, 'pmn.asm')
        io.open(src, 'w', encoding='utf-8', newline='\n').write(body)
        o = os.path.join(w, 'pmn.asm.out')
        rc, out = run([opt, src, '-o', o, '--peep-only'])
        c = counts(out)
        if rc != 0 or not c or c['pm'] != 0:
            bad.append('压栈折 负例(%s): rc=%d cnt=%s' % (nm, rc, c))
        ra, _ = run([ASM, o, '-o', os.path.join(w, 'pmn.exe')])
        if ra != 0:
            bad.append('压栈折 负例(%s): asm_zh 失败 rc=%d' % (nm, ra))
    print('压栈折负例 2 项 pm=0')
    # ===== Gate 6.45：载移折 取栈64 变体（类43 同 --no-fm）=====
    sm1 = '_入口:\n    取栈64 r1, [rsp+8]\n    移64 r2, r1\n    取帧64 r1, [rbp-8]\n    返回\n'
    src = os.path.join(w, 'sm1.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(sm1)
    o = os.path.join(w, 'sm1.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    act = active_text(o)
    if (rc != 0 or not c or c['fm'] != 1 or '取栈64 r2, [rsp+8]' not in act
            or '移64 r2, r1' in act):
        bad.append('载移折 取栈64 SM1: rc=%d cnt=%s act=%r' % (rc, c, act))
    ra, _ = run([ASM, o, '-o', os.path.join(w, 'sm1.exe')])
    if ra != 0:
        bad.append('载移折 取栈64 SM1: asm_zh 汇编失败 rc=%d' % ra)
    o_off = os.path.join(w, 'sm1.nofm.asm')
    rc_off, out_off = run([opt, src, '-o', o_off, '--peep-only', '--no-fm'])
    c2 = counts(out_off)
    act2 = active_text(o_off)
    if rc_off != 0 or not c2 or c2['fm'] != 0 or '移64 r2, r1' not in act2:
        bad.append('载移折 取栈64 SM1: --no-fm 隔离失败 rc=%d cnt=%s act=%r' % (rc_off, c2, act2))
    print('载移折 取栈64 SM1 取栈64 r2,[rsp+8] 全开=%s 关fm=%s' % (c, c2))
    for nm, body in (
        ('rS 活 拒', '_入口:\n    取栈64 r1, [rsp+8]\n    移64 r2, r1\n    加64 r1, r2\n    返回\n'),
        ('rD=rsp 拒', '_入口:\n    取栈64 r1, [rsp+8]\n    移64 r4, r1\n    取帧64 r1, [rbp-8]\n    返回\n'),
    ):
        src = os.path.join(w, 'smn.asm')
        io.open(src, 'w', encoding='utf-8', newline='\n').write(body)
        o = os.path.join(w, 'smn.asm.out')
        rc, out = run([opt, src, '-o', o, '--peep-only'])
        c = counts(out)
        if rc != 0 or not c or c['fm'] != 0:
            bad.append('载移折 取栈64 负例(%s): rc=%d cnt=%s' % (nm, rc, c))
        ra, _ = run([ASM, o, '-o', os.path.join(w, 'smn.exe')])
        if ra != 0:
            bad.append('载移折 取栈64 负例(%s): asm_zh 失败 rc=%d' % (nm, ra))
    print('载移折 取栈64 负例 2 项 fm=0')
    # ===== Gate 6.46：比帧折（类46 同 --no-cm）=====
    for cmnm, cmbody, want in (
        ('CM1', '_入口:\n    取帧32 r0, [rbp-8]\n    比较32 r0, 65\n    置等 al\n    零扩展 eax, al\n    返回\n', '比帧立32 [rbp-8], 65'),
        ('CM2', '_入口:\n    取帧32 r1, [rbp-16]\n    测试 r1, r1\n    取帧32 r1, [rbp-24]\n    返回\n', '比帧立32 [rbp-16], 0'),
        ('CM3', '_入口:\n    取帧32 r0, [rbp-32]\n    测试 r0, r0\n    为零跳 .Lcm3\n    移动 r0, 1\n    返回\n.Lcm3:\n    移动 r0, 2\n    返回\n', '比帧立32 [rbp-32], 0'),
    ):
        src = os.path.join(w, cmnm.lower() + '.asm')
        io.open(src, 'w', encoding='utf-8', newline='\n').write(cmbody)
        o = os.path.join(w, cmnm.lower() + '.all.asm')
        rc, out = run([opt, src, '-o', o, '--peep-only'])
        c = counts(out)
        act = active_text(o)
        if (rc != 0 or not c or c['cm'] != 1 or want not in act
                or '比较32 r0, 65' in act or '测试 r1, r1' in act or '测试 r0, r0' in act):
            bad.append('比帧折 %s: rc=%d cnt=%s act=%r' % (cmnm, rc, c, act))
        ra, _ = run([ASM, o, '-o', os.path.join(w, cmnm.lower() + '.exe')])
        if ra != 0:
            bad.append('比帧折 %s: asm_zh 汇编失败 rc=%d' % (cmnm, ra))
        o_off = os.path.join(w, cmnm.lower() + '.nocm.asm')
        rc_off, out_off = run([opt, src, '-o', o_off, '--peep-only', '--no-cm'])
        c2 = counts(out_off)
        act2 = active_text(o_off)
        if rc_off != 0 or not c2 or c2['cm'] != 0 or '取帧32' not in act2:
            bad.append('比帧折 %s: --no-cm 隔离失败 rc=%d cnt=%s act=%r' % (cmnm, rc_off, c2, act2))
        print('比帧折 %s %s 全开=%s 关cm=%s' % (cmnm, want, c, c2))
    for nm, body in (
        ('rD 活 拒', '_入口:\n    取帧32 r1, [rbp-8]\n    比较32 r1, 65\n    加64 r1, r1\n    返回\n'),
        ('比较32 非立即数 拒', '_入口:\n    比较32 r1, r2\n    取帧32 r1, [rbp-8]\n    比较32 r1, r2\n    取帧32 r1, [rbp-16]\n    返回\n'),
    ):
        src = os.path.join(w, 'cmn.asm')
        io.open(src, 'w', encoding='utf-8', newline='\n').write(body)
        o = os.path.join(w, 'cmn.asm.out')
        rc, out = run([opt, src, '-o', o, '--peep-only'])
        c = counts(out)
        if rc != 0 or not c or c['cm'] != 0:
            bad.append('比帧折 负例(%s): rc=%d cnt=%s' % (nm, rc, c))
        ra, _ = run([ASM, o, '-o', os.path.join(w, 'cmn.exe')])
        if ra != 0:
            bad.append('比帧折 负例(%s): asm_zh 失败 rc=%d' % (nm, ra))
    print('比帧折负例 2 项 cm=0')
    # ===== Gate 6.47：载移折 弹栈 / 取静64 变体（类43 同 --no-fm）=====
    for tsnm, tsbody, want, bad_src in (
        ('TS1', '_入口:\n    弹栈 r1\n    移64 r2, r1\n    取帧64 r1, [rbp-8]\n    返回\n', '弹栈 r2', '移64 r2, r1'),
        ('SL1', '_入口:\n    取静64 rax, [rip+955060]\n    移64 r2, r0\n    取帧64 r0, [rbp-8]\n    返回\n', '取静64 r2, [rip+955060]', '移64 r2, r0'),
    ):
        src = os.path.join(w, tsnm.lower() + '.asm')
        io.open(src, 'w', encoding='utf-8', newline='\n').write(tsbody)
        o = os.path.join(w, tsnm.lower() + '.all.asm')
        rc, out = run([opt, src, '-o', o, '--peep-only'])
        c = counts(out)
        act = active_text(o)
        if (rc != 0 or not c or c['fm'] != 1 or want not in act or bad_src in act):
            bad.append('载移折 %s: rc=%d cnt=%s act=%r' % (tsnm, rc, c, act))
        ra, _ = run([ASM, o, '-o', os.path.join(w, tsnm.lower() + '.exe')])
        if ra != 0:
            bad.append('载移折 %s: asm_zh 汇编失败 rc=%d' % (tsnm, ra))
        o_off = os.path.join(w, tsnm.lower() + '.nofm.asm')
        rc_off, out_off = run([opt, src, '-o', o_off, '--peep-only', '--no-fm'])
        c2 = counts(out_off)
        act2 = active_text(o_off)
        if rc_off != 0 or not c2 or c2['fm'] != 0 or bad_src not in act2:
            bad.append('载移折 %s: --no-fm 隔离失败 rc=%d cnt=%s act=%r' % (tsnm, rc_off, c2, act2))
        print('载移折 %s %s 全开=%s 关fm=%s' % (tsnm, want, c, c2))
    for nm, body in (
        ('rS 活 拒', '_入口:\n    弹栈 r1\n    移64 r2, r1\n    加64 r1, r2\n    返回\n'),
        ('rD=rsp 拒', '_入口:\n    弹栈 r1\n    移64 r4, r1\n    取帧64 r1, [rbp-8]\n    返回\n'),
        ('取静64 r0 活 拒', '_入口:\n    取静64 rax, [rip+955060]\n    移64 r2, r0\n    加64 r0, r2\n    返回\n'),
    ):
        src = os.path.join(w, 'tsn.asm')
        io.open(src, 'w', encoding='utf-8', newline='\n').write(body)
        o = os.path.join(w, 'tsn.asm.out')
        rc, out = run([opt, src, '-o', o, '--peep-only'])
        c = counts(out)
        if rc != 0 or not c or c['fm'] != 0:
            bad.append('载移折 弹栈/取静64 负例(%s): rc=%d cnt=%s' % (nm, rc, c))
        ra, _ = run([ASM, o, '-o', os.path.join(w, 'tsn.exe')])
        if ra != 0:
            bad.append('载移折 弹栈/取静64 负例(%s): asm_zh 失败 rc=%d' % (nm, ra))
    print('载移折 弹栈/取静64 负例 3 项 fm=0')
    # ===== Gate 6.48：比帧折 取静32 变体（类46 同 --no-cm）=====
    for sjnm, sjbody, want in (
        ('SJ1', '_入口:\n    取静32 eax, [rip+955060]\n    测试 r0, r0\n    置等 al\n    零扩展 eax, al\n    返回\n', '比静立32 [rip+955060], 0'),
        ('SJ2', '_入口:\n    取静32 eax, [rip+955060]\n    比较32 r0, 65\n    置等 al\n    零扩展 eax, al\n    返回\n', '比静立32 [rip+955060], 65'),
    ):
        src = os.path.join(w, sjnm.lower() + '.asm')
        io.open(src, 'w', encoding='utf-8', newline='\n').write(sjbody)
        o = os.path.join(w, sjnm.lower() + '.all.asm')
        rc, out = run([opt, src, '-o', o, '--peep-only'])
        c = counts(out)
        act = active_text(o)
        if (rc != 0 or not c or c['cm'] != 1 or want not in act or '取静32' in act or '测试 r0, r0' in act):
            bad.append('比帧折(取静32) %s: rc=%d cnt=%s act=%r' % (sjnm, rc, c, act))
        ra, _ = run([ASM, o, '-o', os.path.join(w, sjnm.lower() + '.exe')])
        if ra != 0:
            bad.append('比帧折(取静32) %s: asm_zh 汇编失败 rc=%d' % (sjnm, ra))
        o_off = os.path.join(w, sjnm.lower() + '.nocm.asm')
        rc_off, out_off = run([opt, src, '-o', o_off, '--peep-only', '--no-cm'])
        c2 = counts(out_off)
        act2 = active_text(o_off)
        if rc_off != 0 or not c2 or c2['cm'] != 0 or '取静32' not in act2:
            bad.append('比帧折(取静32) %s: --no-cm 隔离失败 rc=%d cnt=%s act=%r' % (sjnm, rc_off, c2, act2))
        print('比帧折(取静32) %s %s 全开=%s 关cm=%s' % (sjnm, want, c, c2))
    for nm, body in (
        ('r0 活 拒', '_入口:\n    取静32 eax, [rip+955060]\n    测试 r0, r0\n    加64 r0, r0\n    返回\n'),
        ('寄存器不符 拒', '_入口:\n    取静32 eax, [rip+955060]\n    比较32 r1, 65\n    置等 al\n    零扩展 eax, al\n    返回\n'),
    ):
        src = os.path.join(w, 'sjn.asm')
        io.open(src, 'w', encoding='utf-8', newline='\n').write(body)
        o = os.path.join(w, 'sjn.asm.out')
        rc, out = run([opt, src, '-o', o, '--peep-only'])
        c = counts(out)
        if rc != 0 or not c or c['cm'] != 0:
            bad.append('比帧折(取静32) 负例(%s): rc=%d cnt=%s' % (nm, rc, c))
        ra, _ = run([ASM, o, '-o', os.path.join(w, 'sjn.exe')])
        if ra != 0:
            bad.append('比帧折(取静32) 负例(%s): asm_zh 失败 rc=%d' % (nm, ra))
    print('比帧折(取静32) 负例 2 项 cm=0')
    # ===== Gate 6.49：压栈折 溢写直压（类45 同 --no-pm）=====
    sp1 = '_入口:\n    取帧64 r1, [rbp-8]\n    减栈 8\n    存栈64 [rsp+0], r1\n    取帧64 r1, [rbp-16]\n    返回\n'
    src = os.path.join(w, 'sp1.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(sp1)
    o = os.path.join(w, 'sp1.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    act = active_text(o)
    if (rc != 0 or not c or c['pm'] != 1 or '压帧64 [rbp-8]' not in act
            or '减栈 8' in act or '存栈64' in act or '取帧64 r1, [rbp-8]' in act):
        bad.append('压栈折 溢写直压 SP1: rc=%d cnt=%s act=%r' % (rc, c, act))
    ra, _ = run([ASM, o, '-o', os.path.join(w, 'sp1.exe')])
    if ra != 0:
        bad.append('压栈折 溢写直压 SP1: asm_zh 汇编失败 rc=%d' % ra)
    o_off = os.path.join(w, 'sp1.nopm.asm')
    rc_off, out_off = run([opt, src, '-o', o_off, '--peep-only', '--no-pm'])
    c2 = counts(out_off)
    act2 = active_text(o_off)
    if rc_off != 0 or not c2 or c2['pm'] != 0 or '取帧64 r1, [rbp-8]' not in act2:
        bad.append('压栈折 溢写直压 SP1: --no-pm 隔离失败 rc=%d cnt=%s act=%r' % (rc_off, c2, act2))
    print('压栈折 溢写直压 SP1 压帧64 [rbp-8] 全开=%s 关pm=%s' % (c, c2))
    for nm, body in (
        ('rD 活 拒', '_入口:\n    取帧64 r1, [rbp-8]\n    减栈 8\n    存栈64 [rsp+0], r1\n    加64 r1, r1\n    返回\n'),
        ('存栈寄存器不符 拒', '_入口:\n    取帧64 r1, [rbp-8]\n    减栈 8\n    存栈64 [rsp+0], r2\n    取帧64 r1, [rbp-16]\n    返回\n'),
    ):
        src = os.path.join(w, 'spn.asm')
        io.open(src, 'w', encoding='utf-8', newline='\n').write(body)
        o = os.path.join(w, 'spn.asm.out')
        rc, out = run([opt, src, '-o', o, '--peep-only'])
        c = counts(out)
        if rc != 0 or not c or c['pm'] != 0:
            bad.append('压栈折 溢写直压 负例(%s): rc=%d cnt=%s' % (nm, rc, c))
        ra, _ = run([ASM, o, '-o', os.path.join(w, 'spn.exe')])
        if ra != 0:
            bad.append('压栈折 溢写直压 负例(%s): asm_zh 失败 rc=%d' % (nm, ra))
    print('压栈折 溢写直压 负例 2 项 pm=0')
    # ===== Gate 6.50：浮指令 GPR 掩码识别 + 载移折 取静32/宽交叉 变体（类43 同 --no-fm）=====
    for fmnm, fmb, want, bad_src in (
        ('QJ1', '_入口:\n    取静32 eax, [rip+955060]\n    移32 r1, r0\n    取帧32 r0, [rbp-8]\n    加64 r2, r1\n    返回\n', '取静32 r1, [rip+955060]', '取静32 eax'),
        ('X32', '_入口:\n    取帧32 r1, [rbp-8]\n    移64 r2, r1\n    取帧32 r1, [rbp-16]\n    返回\n', '取帧32 r2, [rbp-8]', '移64 r2, r1'),
        ('X64', '_入口:\n    取帧64 r1, [rbp-8]\n    移32 r2, r1\n    取帧32 r1, [rbp-16]\n    返回\n', '取帧32 r2, [rbp-8]', '移32 r2, r1'),
    ):
        src = os.path.join(w, fmnm.lower() + '.asm')
        io.open(src, 'w', encoding='utf-8', newline='\n').write(fmb)
        o = os.path.join(w, fmnm.lower() + '.all.asm')
        rc, out = run([opt, src, '-o', o, '--peep-only'])
        c = counts(out)
        act = active_text(o)
        if rc != 0 or not c or c['fm'] != 1 or want not in act or bad_src in act:
            bad.append('载移折 %s: rc=%d cnt=%s act=%r' % (fmnm, rc, c, act))
        ra, _ = run([ASM, o, '-o', os.path.join(w, fmnm.lower() + '.exe')])
        if ra != 0:
            bad.append('载移折 %s: asm_zh 汇编失败 rc=%d' % (fmnm, ra))
        o_off = os.path.join(w, fmnm.lower() + '.nofm.asm')
        rc_off, out_off = run([opt, src, '-o', o_off, '--peep-only', '--no-fm'])
        c2 = counts(out_off)
        act2 = active_text(o_off)
        if rc_off != 0 or not c2 or c2['fm'] != 0 or bad_src not in act2:
            bad.append('载移折 %s: --no-fm 隔离失败 rc=%d cnt=%s act=%r' % (fmnm, rc_off, c2, act2))
        print('载移折 %s %s 全开=%s 关fm=%s' % (fmnm, want, c, c2))
    # 浮指令不读写 GPR ⟹ 死分析越过（pm 路径 g6寄死 / fm 路径 ef寄死）
    fpp = '_入口:\n    取帧64 r1, [rbp-8]\n    压栈 r1\n    浮取帧 xmm0, [rbp-16]\n    取帧64 r1, [rbp-24]\n    返回\n'
    src = os.path.join(w, 'fpp.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(fpp)
    o = os.path.join(w, 'fpp.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    act = active_text(o)
    if rc != 0 or not c or c['pm'] != 1 or '压帧64 [rbp-8]' not in act:
        bad.append('浮掩码 FPP: rc=%d cnt=%s act=%r' % (rc, c, act))
    ra, _ = run([ASM, o, '-o', os.path.join(w, 'fpp.exe')])
    if ra != 0:
        bad.append('浮掩码 FPP: asm_zh 汇编失败 rc=%d' % ra)
    o_off = os.path.join(w, 'fpp.nopm.asm')
    rc_off, out_off = run([opt, src, '-o', o_off, '--peep-only', '--no-pm'])
    c2 = counts(out_off)
    act2 = active_text(o_off)
    if rc_off != 0 or not c2 or c2['pm'] != 0 or '取帧64 r1, [rbp-8]' not in act2:
        bad.append('浮掩码 FPP: --no-pm 隔离失败 rc=%d cnt=%s act=%r' % (rc_off, c2, act2))
    print('浮掩码 FPP 压帧64 [rbp-8] 全开=%s 关pm=%s' % (c, c2))
    fpf = '_入口:\n    取帧32 r1, [rbp-8]\n    移32 r2, r1\n    浮取帧 xmm0, [rbp-16]\n    取帧32 r1, [rbp-24]\n    返回\n'
    src = os.path.join(w, 'fpf.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(fpf)
    o = os.path.join(w, 'fpf.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    act = active_text(o)
    if rc != 0 or not c or c['fm'] != 1 or '取帧32 r2, [rbp-8]' not in act:
        bad.append('浮掩码 FPF: rc=%d cnt=%s act=%r' % (rc, c, act))
    ra, _ = run([ASM, o, '-o', os.path.join(w, 'fpf.exe')])
    if ra != 0:
        bad.append('浮掩码 FPF: asm_zh 汇编失败 rc=%d' % ra)
    o_off = os.path.join(w, 'fpf.nofm.asm')
    rc_off, out_off = run([opt, src, '-o', o_off, '--peep-only', '--no-fm'])
    c2 = counts(out_off)
    act2 = active_text(o_off)
    if rc_off != 0 or not c2 or c2['fm'] != 0 or '移32 r2, r1' not in act2:
        bad.append('浮掩码 FPF: --no-fm 隔离失败 rc=%d cnt=%s act=%r' % (rc_off, c2, act2))
    print('浮掩码 FPF 取帧32 r2 全开=%s 关fm=%s' % (c, c2))
    for nm, body, key in (
        ('r0 活 拒', '_入口:\n    取静32 eax, [rip+955060]\n    移32 r1, r0\n    加64 r0, r1\n    返回\n', 'fm'),
        ('宽交叉 rS 活 拒', '_入口:\n    取帧32 r1, [rbp-8]\n    移64 r2, r1\n    加64 r1, r2\n    返回\n', 'fm'),
        ('浮掩码 rS 活 拒', '_入口:\n    取帧32 r1, [rbp-8]\n    移32 r2, r1\n    浮取帧 xmm0, [rbp-16]\n    加64 r1, r2\n    返回\n', 'fm'),
        ('浮地址引用 r 拒', '_入口:\n    取帧32 r1, [rbp-8]\n    移32 r2, r1\n    浮取 xmm0, [r1]\n    取帧32 r1, [rbp-24]\n    返回\n', 'fm'),
        ('浮掩码 pm rD 活 拒', '_入口:\n    取帧64 r1, [rbp-8]\n    压栈 r1\n    浮取帧 xmm0, [rbp-16]\n    加64 r1, r1\n    返回\n', 'pm'),
    ):
        src = os.path.join(w, 'fpn.asm')
        io.open(src, 'w', encoding='utf-8', newline='\n').write(body)
        o = os.path.join(w, 'fpn.asm.out')
        rc, out = run([opt, src, '-o', o, '--peep-only'])
        c = counts(out)
        if rc != 0 or not c or c[key] != 0:
            bad.append('Gate6.50 负例(%s): rc=%d cnt=%s' % (nm, rc, c))
        ra, _ = run([ASM, o, '-o', os.path.join(w, 'fpn.exe')])
        if ra != 0:
            bad.append('Gate6.50 负例(%s): asm_zh 失败 rc=%d' % (nm, ra))
    print('Gate6.50 负例 5 项 折叠=0')
    # ===== Gate 6.51：g6显名 扩显式算术/移位/位/交换（死分析白名单覆盖）=====
    # EF 路径：移动 r1,K + 移64 r3,r1 的 ef寄死 越过 左移（立即数形态）
    ef51 = '_入口:\n    移动 r1, 3\n    移64 r3, r1\n    左移 r3, 2\n    移动 r1, 9\n    返回\n'
    src = os.path.join(w, 'ef51.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(ef51)
    o = os.path.join(w, 'ef51.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    act = active_text(o)
    if rc != 0 or not c or c['ef'] != 1 or '移动 r3, 3' not in act or '移64 r3, r1' in act:
        bad.append('Gate6.51 EF51: rc=%d cnt=%s act=%r' % (rc, c, act))
    ra, _ = run([ASM, o, '-o', os.path.join(w, 'ef51.exe')])
    if ra != 0:
        bad.append('Gate6.51 EF51: asm_zh 汇编失败 rc=%d' % ra)
    o_off = os.path.join(w, 'ef51.noef.asm')
    rc_off, out_off = run([opt, src, '-o', o_off, '--peep-only', '--no-ef'])
    c2 = counts(out_off)
    act2 = active_text(o_off)
    if rc_off != 0 or not c2 or c2['ef'] != 0 or '移64 r3, r1' not in act2:
        bad.append('Gate6.51 EF51: --no-ef 隔离失败 rc=%d cnt=%s act=%r' % (rc_off, c2, act2))
    print('Gate6.51 EF51 移动 r3, 3 全开=%s 关ef=%s' % (c, c2))
    # FM 路径：取帧64+移64 的 ef寄死 越过 乘64
    fm51 = '_入口:\n    取帧64 r1, [rbp-8]\n    移64 r2, r1\n    乘64 r3, r2\n    移动 r1, 0\n    加64 r4, r3\n    返回\n'
    src = os.path.join(w, 'fm51.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(fm51)
    o = os.path.join(w, 'fm51.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    act = active_text(o)
    if rc != 0 or not c or c['fm'] != 1 or '取帧64 r2, [rbp-8]' not in act or '移64 r2, r1' in act:
        bad.append('Gate6.51 FM51: rc=%d cnt=%s act=%r' % (rc, c, act))
    ra, _ = run([ASM, o, '-o', os.path.join(w, 'fm51.exe')])
    if ra != 0:
        bad.append('Gate6.51 FM51: asm_zh 汇编失败 rc=%d' % ra)
    o_off = os.path.join(w, 'fm51.nofm.asm')
    rc_off, out_off = run([opt, src, '-o', o_off, '--peep-only', '--no-fm'])
    c2 = counts(out_off)
    act2 = active_text(o_off)
    if rc_off != 0 or not c2 or c2['fm'] != 0 or '移64 r2, r1' not in act2:
        bad.append('Gate6.51 FM51: --no-fm 隔离失败 rc=%d cnt=%s act=%r' % (rc_off, c2, act2))
    print('Gate6.51 FM51 取帧64 r2 全开=%s 关fm=%s' % (c, c2))
    # PM 路径：取帧64+压栈 的 g6寄死 越过 交换
    pm51 = '_入口:\n    取帧64 r1, [rbp-8]\n    压栈 r1\n    交换 r2, r3\n    移动 r1, 0\n    返回\n'
    src = os.path.join(w, 'pm51.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(pm51)
    o = os.path.join(w, 'pm51.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    act = active_text(o)
    if rc != 0 or not c or c['pm'] != 1 or '压帧64 [rbp-8]' not in act:
        bad.append('Gate6.51 PM51: rc=%d cnt=%s act=%r' % (rc, c, act))
    ra, _ = run([ASM, o, '-o', os.path.join(w, 'pm51.exe')])
    if ra != 0:
        bad.append('Gate6.51 PM51: asm_zh 汇编失败 rc=%d' % ra)
    o_off = os.path.join(w, 'pm51.nopm.asm')
    rc_off, out_off = run([opt, src, '-o', o_off, '--peep-only', '--no-pm'])
    c2 = counts(out_off)
    act2 = active_text(o_off)
    if rc_off != 0 or not c2 or c2['pm'] != 0 or '压栈 r1' not in act2:
        bad.append('Gate6.51 PM51: --no-pm 隔离失败 rc=%d cnt=%s act=%r' % (rc_off, c2, act2))
    print('Gate6.51 PM51 压帧64 [rbp-8] 全开=%s 关pm=%s' % (c, c2))
    for nm, body, key in (
        ('隐式cl 算术右移 拒', '_入口:\n    取帧64 r1, [rbp-8]\n    移64 r2, r1\n    算术右移 r3\n    移动 r1, 0\n    返回\n', 'fm'),
        ('隐式rax 乘32 拒', '_入口:\n    取帧64 r1, [rbp-8]\n    移64 r2, r1\n    乘32 r3, r4\n    移动 r1, 0\n    返回\n', 'fm'),
        ('乘64 引用 r 拒', '_入口:\n    取帧64 r1, [rbp-8]\n    移64 r2, r1\n    乘64 r3, r1\n    移动 r1, 9\n    返回\n', 'fm'),
        ('左移 cl 引用 r 拒', '_入口:\n    移动 r1, 3\n    移64 r3, r1\n    左移 r3, cl\n    移动 r1, 9\n    返回\n', 'ef'),
        ('交换引用 r 拒', '_入口:\n    取帧64 r1, [rbp-8]\n    压栈 r1\n    交换 r2, r1\n    移动 r1, 0\n    返回\n', 'pm'),
    ):
        src = os.path.join(w, 'n51.asm')
        io.open(src, 'w', encoding='utf-8', newline='\n').write(body)
        o = os.path.join(w, 'n51.asm.out')
        rc, out = run([opt, src, '-o', o, '--peep-only'])
        c = counts(out)
        if rc != 0 or not c or c[key] != 0:
            bad.append('Gate6.51 负例(%s): rc=%d cnt=%s' % (nm, rc, c))
        ra, _ = run([ASM, o, '-o', os.path.join(w, 'n51.exe')])
        if ra != 0:
            bad.append('Gate6.51 负例(%s): asm_zh 失败 rc=%d' % (nm, ra))
    print('Gate6.51 负例 5 项 折叠=0')
    # ===== Gate 6.52：比帧折 64 位变体（类46 同 --no-cm）=====
    for bjnm, bjb, want in (
        ('BJ641', '_入口:\n    取帧64 r1, [rbp-8]\n    测试64 r1, r1\n    取帧64 r1, [rbp-16]\n    返回\n', '比帧立64 [rbp-8], 0'),
        ('BJ642', '_入口:\n    取帧64 r1, [rbp-16]\n    比较64 r1, 65\n    取帧64 r1, [rbp-24]\n    返回\n', '比帧立64 [rbp-16], 65'),
    ):
        src = os.path.join(w, bjnm.lower() + '.asm')
        io.open(src, 'w', encoding='utf-8', newline='\n').write(bjb)
        o = os.path.join(w, bjnm.lower() + '.all.asm')
        rc, out = run([opt, src, '-o', o, '--peep-only'])
        c = counts(out)
        act = active_text(o)
        if rc != 0 or not c or c['cm'] != 1 or want not in act or '测试64 r1, r1' in act or '比较64 r1, 65' in act:
            bad.append('Gate6.52 %s: rc=%d cnt=%s act=%r' % (bjnm, rc, c, act))
        ra, _ = run([ASM, o, '-o', os.path.join(w, bjnm.lower() + '.exe')])
        if ra != 0:
            bad.append('Gate6.52 %s: asm_zh 汇编失败 rc=%d' % (bjnm, ra))
        o_off = os.path.join(w, bjnm.lower() + '.nocm.asm')
        rc_off, out_off = run([opt, src, '-o', o_off, '--peep-only', '--no-cm'])
        c2 = counts(out_off)
        act2 = active_text(o_off)
        if rc_off != 0 or not c2 or c2['cm'] != 0 or '取帧64 r1' not in act2:
            bad.append('Gate6.52 %s: --no-cm 隔离失败 rc=%d cnt=%s act=%r' % (bjnm, rc_off, c2, act2))
        print('Gate6.52 %s %s 全开=%s 关cm=%s' % (bjnm, want, c, c2))
    for nm, body in (
        ('测试32 配取帧64 拒', '_入口:\n    取帧64 r0, [rbp-8]\n    测试 r0, r0\n    取帧64 r0, [rbp-16]\n    返回\n'),
        ('rD 活 拒', '_入口:\n    取帧64 r1, [rbp-8]\n    测试64 r1, r1\n    加64 r1, r1\n    返回\n'),
        ('比较32 配取帧64 拒', '_入口:\n    取帧64 r1, [rbp-8]\n    比较32 r1, 65\n    取帧64 r1, [rbp-16]\n    返回\n'),
    ):
        src = os.path.join(w, 'n52c.asm')
        io.open(src, 'w', encoding='utf-8', newline='\n').write(body)
        o = os.path.join(w, 'n52c.asm.out')
        rc, out = run([opt, src, '-o', o, '--peep-only'])
        c = counts(out)
        if rc != 0 or not c or c['cm'] != 0:
            bad.append('Gate6.52 负例(%s): rc=%d cnt=%s' % (nm, rc, c))
        ra, _ = run([ASM, o, '-o', os.path.join(w, 'n52c.exe')])
        if ra != 0:
            bad.append('Gate6.52 负例(%s): asm_zh 失败 rc=%d' % (nm, ra))
    print('Gate6.52 负例 3 项 cm=0')
    # ===== Gate 6.53：置测折 死物化消除（类36 扩展，--no-bf 同关）=====
    for dfnm, dfb, want, forbid in (
        ('DF1', '_入口:\n    比较 r1, r2\n    置等 al\n    零扩展 eax, al\n    测试 r0, r0\n    为零跳 .Ldf1\n    取帧64 r0, [rbp-8]\n.Ldf1:\n    取帧64 r0, [rbp-16]\n    返回\n', '非零跳 .Ldf1', ('置等 al', '零扩展 eax, al', '测试 r0, r0')),
        ('DF2', '_入口:\n    比较 r1, r2\n    置等 al\n    零扩展 eax, al\n    测试 r0, r0\n    小跳 .Ldf2\n    取帧64 r0, [rbp-8]\n.Ldf2:\n    取帧64 r0, [rbp-16]\n    返回\n', None, ('小跳', '置等 al', '零扩展 eax, al', '测试 r0, r0')),
        ('DF3', '_入口:\n    比较 r1, r2\n    置等 al\n    零扩展 eax, al\n    测试 r0, r0\n    大于等跳 .Ldf3\n    取帧64 r0, [rbp-8]\n.Ldf3:\n    取帧64 r0, [rbp-16]\n    返回\n', '跳转 .Ldf3', ('大于等跳', '置等 al', '零扩展 eax, al', '测试 r0, r0')),
    ):
        src = os.path.join(w, dfnm.lower() + '.asm')
        io.open(src, 'w', encoding='utf-8', newline='\n').write(dfb)
        o = os.path.join(w, dfnm.lower() + '.all.asm')
        rc, out = run([opt, src, '-o', o, '--peep-only'])
        c = counts(out)
        act = active_text(o)
        ok = (rc == 0 and c and c['bf'] == 1 and (want is None or want in act)
              and all(f not in act for f in forbid))
        if not ok:
            bad.append('Gate6.53 %s: rc=%d cnt=%s act=%r' % (dfnm, rc, c, act))
        ra, _ = run([ASM, o, '-o', os.path.join(w, dfnm.lower() + '.exe')])
        if ra != 0:
            bad.append('Gate6.53 %s: asm_zh 汇编失败 rc=%d' % (dfnm, ra))
        o_off = os.path.join(w, dfnm.lower() + '.nobf.asm')
        rc_off, out_off = run([opt, src, '-o', o_off, '--peep-only', '--no-bf'])
        c2 = counts(out_off)
        act2 = active_text(o_off)
        if rc_off != 0 or not c2 or c2['bf'] != 0 or '置等 al' not in act2:
            bad.append('Gate6.53 %s: --no-bf 隔离失败 rc=%d cnt=%s act=%r' % (dfnm, rc_off, c2, act2))
        print('Gate6.53 %s 全开=%s 关bf=%s' % (dfnm, c, c2))
    # 负例 1：r0 活（物化保留，走 6.19 单形态）
    dfn1 = '_入口:\n    比较 r1, r2\n    置等 al\n    零扩展 eax, al\n    测试 r0, r0\n    为零跳 .Ldfn\n    取帧64 r3, [rbp-8]\n.Ldfn:\n    加64 r0, r0\n    返回\n'
    src = os.path.join(w, 'dfn1.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(dfn1)
    o = os.path.join(w, 'dfn1.asm.out')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    act = active_text(o)
    if rc != 0 or not c or c['bf'] != 1 or '置等 al' not in act or '零扩展 eax, al' not in act or '非零跳 .Ldfn' not in act:
        bad.append('Gate6.53 DFN1(r0 活保物化): rc=%d cnt=%s act=%r' % (rc, c, act))
    ra, _ = run([ASM, o, '-o', os.path.join(w, 'dfn1.exe')])
    if ra != 0:
        bad.append('Gate6.53 DFN1: asm_zh 失败 rc=%d' % ra)
    for nm, body in (
        ('测试非r0 拒', '_入口:\n    比较 r1, r2\n    置等 al\n    零扩展 eax, al\n    测试 r1, r1\n    为零跳 .Ldfn\n    取帧64 r0, [rbp-8]\n.Ldfn:\n    取帧64 r0, [rbp-16]\n    返回\n'),
        ('无零扩展 拒', '_入口:\n    比较 r1, r2\n    置等 al\n    测试 r0, r0\n    为零跳 .Ldfn\n    取帧64 r0, [rbp-8]\n.Ldfn:\n    取帧64 r0, [rbp-16]\n    返回\n'),
    ):
        src = os.path.join(w, 'dfn2.asm')
        io.open(src, 'w', encoding='utf-8', newline='\n').write(body)
        o = os.path.join(w, 'dfn2.asm.out')
        rc, out = run([opt, src, '-o', o, '--peep-only'])
        c = counts(out)
        if rc != 0 or not c or c['bf'] != 0:
            bad.append('Gate6.53 负例(%s): rc=%d cnt=%s' % (nm, rc, c))
        ra, _ = run([ASM, o, '-o', os.path.join(w, 'dfn2.exe')])
        if ra != 0:
            bad.append('Gate6.53 负例(%s): asm_zh 失败 rc=%d' % (nm, ra))
    print('Gate6.53 负例 3 项 (DFN1 保物化 + 2 拒)')
    # ===== Gate 6.54：置测死物化 收尾（低于等跳 fallback + g6寄死 活性）=====
    df4 = '_入口:\n    比较 r1, r2\n    置高 al\n    零扩展 eax, al\n    测试 r0, r0\n    为零跳 .Ldf4\n    取帧64 r0, [rbp-8]\n.Ldf4:\n    取帧64 r0, [rbp-16]\n    返回\n'
    src = os.path.join(w, 'df4.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(df4)
    o = os.path.join(w, 'df4.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    act = active_text(o)
    if rc != 0 or not c or c['bf'] != 1 or '低于等跳 .Ldf4' not in act or '置高 al' in act or '零扩展 eax, al' in act or '测试 r0, r0' in act:
        bad.append('Gate6.54 DF4: rc=%d cnt=%s act=%r' % (rc, c, act))
    ra, _ = run([ASM, o, '-o', os.path.join(w, 'df4.exe')])
    if ra != 0:
        bad.append('Gate6.54 DF4: asm_zh 汇编失败 rc=%d' % ra)
    o_off = os.path.join(w, 'df4.nobf.asm')
    rc_off, out_off = run([opt, src, '-o', o_off, '--peep-only', '--no-bf'])
    c2 = counts(out_off)
    act2 = active_text(o_off)
    if rc_off != 0 or not c2 or c2['bf'] != 0 or '置高 al' not in act2 or '低于等跳 .Ldf4' not in act2:
        bad.append('Gate6.54 DF4: --no-bf 隔离失败 rc=%d cnt=%s act=%r' % (rc_off, c2, act2))
    print('Gate6.54 DF4 低于等跳 .Ldf4 全开=%s 关bf=%s' % (c, c2))
    # ===== Gate 6.55：g6显名 扩显式内存/帧/栈 + g6寄死 排 r4/r5 + 6.7 移乘折 ①③ 扩展 =====
    # LM0：移乘折③（r0 形态）经 g6显名 穿透 压栈64/存64 后命中（--no-sr 隔离）
    lm0 = '_入口:\n    移动 r0, 8\n    移32 r9, r0\n    乘 r11, r9\n    取帧64 r0, [rbp-8]\n    压栈64 [r0]\n    存64 [r3], r0\n    返回\n'
    src = os.path.join(w, 'lm0.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(lm0)
    o = os.path.join(w, 'lm0.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    act = active_text(o)
    if rc != 0 or not c or c['sr'] != 1 or '左移 r11, 3' not in act or '移动 r0, 8' in act or '移32 r9, r0' in act or '乘 r11, r9' in act:
        bad.append('Gate6.55 LM0: rc=%d cnt=%s act=%r' % (rc, c, act))
    ra, _ = run([ASM, o, '-o', os.path.join(w, 'lm0.exe')])
    if ra != 0:
        bad.append('Gate6.55 LM0: asm_zh 汇编失败 rc=%d' % ra)
    o_off = os.path.join(w, 'lm0.nosr.asm')
    rc_off, out_off = run([opt, src, '-o', o_off, '--peep-only', '--no-sr'])
    c2 = counts(out_off)
    act2 = active_text(o_off)
    if rc_off != 0 or not c2 or c2['sr'] != 0 or '左移 r11, 3' in act2 or '乘 r11, r9' not in act2:
        bad.append('Gate6.55 LM0: --no-sr 隔离失败 rc=%d cnt=%s act=%r' % (rc_off, c2, act2))
    print('Gate6.55 LM0 全开=%s 关sr=%s' % (c, c2))
    # LM1：移乘折③ 任意 rX（r1）—— 移动 r1,8 / 移32 r9,r1 / 乘 r11,r9 ⟹ 左移 r11, 3（--no-sr 隔离）
    lm1 = '_入口:\n    移动 r1, 8\n    移32 r9, r1\n    乘 r11, r9\n    取帧64 r0, [rbp-8]\n    压栈64 [r0]\n    存64 [r3], r0\n    返回\n'
    src = os.path.join(w, 'lm1.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(lm1)
    o = os.path.join(w, 'lm1.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    act = active_text(o)
    if rc != 0 or not c or c['sr'] != 1 or '左移 r11, 3' not in act or '移动 r1, 8' in act or '移32 r9, r1' in act or '乘 r11, r9' in act:
        bad.append('Gate6.55 LM1: rc=%d cnt=%s act=%r' % (rc, c, act))
    ra, _ = run([ASM, o, '-o', os.path.join(w, 'lm1.exe')])
    if ra != 0:
        bad.append('Gate6.55 LM1: asm_zh 汇编失败 rc=%d' % ra)
    o_off = os.path.join(w, 'lm1.nosr.asm')
    rc_off, out_off = run([opt, src, '-o', o_off, '--peep-only', '--no-sr'])
    c2 = counts(out_off)
    act2 = active_text(o_off)
    if rc_off != 0 or not c2 or c2['sr'] != 0 or '左移 r11, 3' in act2 or '乘 r11, r9' not in act2:
        bad.append('Gate6.55 LM1: --no-sr 隔离失败 rc=%d cnt=%s act=%r' % (rc_off, c2, act2))
    print('Gate6.55 LM1 全开=%s 关sr=%s' % (c, c2))
    # LM2：移乘折① 任意 rX + 乘64 —— 移动 r1,4 / 乘64 r3,r1 ⟹ 左移64 r3, 2（--no-sr 隔离）
    lm2 = '_入口:\n    移动 r1, 4\n    乘64 r3, r1\n    取帧64 r0, [rbp-8]\n    压栈64 [r0]\n    存64 [r3], r0\n    返回\n'
    src = os.path.join(w, 'lm2.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(lm2)
    o = os.path.join(w, 'lm2.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    act = active_text(o)
    if rc != 0 or not c or c['sr'] != 1 or '左移64 r3, 2' not in act or '移动 r1, 4' in act or '乘64 r3, r1' in act:
        bad.append('Gate6.55 LM2: rc=%d cnt=%s act=%r' % (rc, c, act))
    ra, _ = run([ASM, o, '-o', os.path.join(w, 'lm2.exe')])
    if ra != 0:
        bad.append('Gate6.55 LM2: asm_zh 汇编失败 rc=%d' % ra)
    o_off = os.path.join(w, 'lm2.nosr.asm')
    rc_off, out_off = run([opt, src, '-o', o_off, '--peep-only', '--no-sr'])
    c2 = counts(out_off)
    act2 = active_text(o_off)
    if rc_off != 0 or not c2 or c2['sr'] != 0 or '左移64 r3, 2' in act2 or '乘64 r3, r1' not in act2:
        bad.append('Gate6.55 LM2: --no-sr 隔离失败 rc=%d cnt=%s act=%r' % (rc_off, c2, act2))
    print('Gate6.55 LM2 全开=%s 关sr=%s' % (c, c2))
    for nm, body in (
        ('rX 活 拒', '_入口:\n    移动 r1, 4\n    乘 r3, r1\n    加64 r1, r1\n    返回\n'),
        ('K 非 2^p 拒', '_入口:\n    移动 r1, 3\n    移32 r9, r1\n    乘 r11, r9\n    返回\n'),
        ('rD==rT 拒', '_入口:\n    移动 r1, 8\n    移32 r9, r1\n    乘 r9, r9\n    取帧64 r0, [rbp-8]\n    压栈64 [r0]\n    存64 [r3], r0\n    返回\n'),
    ):
        src = os.path.join(w, 'lmn.asm')
        io.open(src, 'w', encoding='utf-8', newline='\n').write(body)
        o = os.path.join(w, 'lmn.asm.out')
        rc, out = run([opt, src, '-o', o, '--peep-only'])
        c = counts(out)
        act = active_text(o)
        if rc != 0 or not c or '左移' in act:
            bad.append('Gate6.55 负例(%s): rc=%d cnt=%s act=%r' % (nm, rc, c, act))
        ra, _ = run([ASM, o, '-o', os.path.join(w, 'lmn.exe')])
        if ra != 0:
            bad.append('Gate6.55 负例(%s): asm_zh 失败 rc=%d' % (nm, ra))
    print('Gate6.55 负例 3 项 不折')
    # ===== Gate 6.56：乘 1 恒等消除（类28 移乘折 ① K==1；--no-sr 隔离）=====
    lm3 = '_入口:\n    移动 r1, 1\n    乘64 r3, r1\n    加64 r0, r3\n    返回\n'
    src = os.path.join(w, 'lm3.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(lm3)
    o = os.path.join(w, 'lm3.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    act = active_text(o)
    if rc != 0 or not c or c['sr'] != 1 or '加64 r0, r3' not in act or '移动 r1, 1' in act or '乘64 r3, r1' in act:
        bad.append('Gate6.56 LM3: rc=%d cnt=%s act=%r' % (rc, c, act))
    ra, _ = run([ASM, o, '-o', os.path.join(w, 'lm3.exe')])
    if ra != 0:
        bad.append('Gate6.56 LM3: asm_zh 汇编失败 rc=%d' % ra)
    o_off = os.path.join(w, 'lm3.nosr.asm')
    rc_off, out_off = run([opt, src, '-o', o_off, '--peep-only', '--no-sr'])
    c2 = counts(out_off)
    act2 = active_text(o_off)
    if rc_off != 0 or not c2 or c2['sr'] != 0 or '乘64 r3, r1' not in act2:
        bad.append('Gate6.56 LM3: --no-sr 隔离失败 rc=%d cnt=%s act=%r' % (rc_off, c2, act2))
    print('Gate6.56 LM3 全开=%s 关sr=%s' % (c, c2))
    for nm, body in (
        ('flags 未重写 拒', '_入口:\n    移动 r1, 1\n    乘64 r3, r1\n    为零跳 .Lf1\n.Lf1:\n    返回\n'),
        ('rX 活 拒', '_入口:\n    移动 r1, 1\n    乘64 r3, r1\n    加64 r1, r1\n    加64 r0, r1\n    返回\n'),
        ('K 非1非2^p 拒', '_入口:\n    移动 r1, 9\n    乘 r3, r1\n    加64 r0, r3\n    返回\n'),
    ):
        src = os.path.join(w, 'lm3n.asm')
        io.open(src, 'w', encoding='utf-8', newline='\n').write(body)
        o = os.path.join(w, 'lm3n.asm.out')
        rc, out = run([opt, src, '-o', o, '--peep-only'])
        c = counts(out)
        act = active_text(o)
        if rc != 0 or not c or c['sr'] != 0 or '乘' not in act or '左移' in act:
            bad.append('Gate6.56 负例(%s): rc=%d cnt=%s act=%r' % (nm, rc, c, act))
        ra, _ = run([ASM, o, '-o', os.path.join(w, 'lm3n.exe')])
        if ra != 0:
            bad.append('Gate6.56 负例(%s): asm_zh 失败 rc=%d' % (nm, ra))
    print('Gate6.56 负例 3 项 不折')
    # ===== Gate 6.58：修正 6.57 调用死判定（仅 r0 且 调用前一行 为参数装载 移64 r1|r2|r8|r9,r0）；纯写名 符号扩展字节 含逗号 =====
    # LM4（负例）：调系统 前一行 非 参数装载 移64 → r0 不判死 ⟹ 装填合 D 不折
    lm4 = '_入口:\n    移动 r0, 1\n    存帧32 [rbp-8], r0\n    调系统 5\n    返回\n'
    src = os.path.join(w, 'lm4.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(lm4)
    o = os.path.join(w, 'lm4.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    act = active_text(o)
    if rc != 0 or not c or c['ef'] != 0 or '存帧立32' in act or '存帧32 [rbp-8], r0' not in act:
        bad.append('Gate6.58 LM4(负): rc=%d cnt=%s act=%r' % (rc, c, act))
    ra, _ = run([ASM, o, '-o', os.path.join(w, 'lm4.exe')])
    if ra != 0:
        bad.append('Gate6.58 LM4: asm_zh 汇编失败 rc=%d' % ra)
    print('Gate6.58 LM4 负例 不折 ef=%s' % c)
    # LM5（负例）：r9 经 调系统 保守（非 r0 / 非 前参装0）⟹ 移乘折 不折
    lm5 = '_入口:\n    移动 r9, 8\n    乘 r10, r9\n    调系统 5\n    返回\n'
    src = os.path.join(w, 'lm5.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(lm5)
    o = os.path.join(w, 'lm5.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    act = active_text(o)
    if rc != 0 or not c or c['sr'] != 0 or '左移' in act or '乘 r10, r9' not in act:
        bad.append('Gate6.58 LM5(负): rc=%d cnt=%s act=%r' % (rc, c, act))
    ra, _ = run([ASM, o, '-o', os.path.join(w, 'lm5.exe')])
    if ra != 0:
        bad.append('Gate6.58 LM5: asm_zh 汇编失败 rc=%d' % ra)
    print('Gate6.58 LM5 负例 不折 sr=%s' % c)
    # LM6（正例）：取栈64 r0 + 移64 r1,r0 + 调系统（调用前一行 为 参数装载）⟹ 取栈64 r1（--no-fm 隔离）
    lm6 = '_入口:\n    取栈64 r0, [rsp+40]\n    移64 r1, r0\n    调系统 5\n    返回\n'
    src = os.path.join(w, 'lm6.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(lm6)
    o = os.path.join(w, 'lm6.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out)
    act = active_text(o)
    if rc != 0 or not c or c['fm'] != 1 or '取栈64 r1, [rsp+40]' not in act or '移64 r1, r0' in act:
        bad.append('Gate6.58 LM6: rc=%d cnt=%s act=%r' % (rc, c, act))
    ra, _ = run([ASM, o, '-o', os.path.join(w, 'lm6.exe')])
    if ra != 0:
        bad.append('Gate6.58 LM6: asm_zh 汇编失败 rc=%d' % ra)
    o_off = os.path.join(w, 'lm6.nofm.asm')
    rc_off, out_off = run([opt, src, '-o', o_off, '--peep-only', '--no-fm'])
    c2 = counts(out_off)
    act2 = active_text(o_off)
    if rc_off != 0 or not c2 or c2['fm'] != 0 or '移64 r1, r0' not in act2:
        bad.append('Gate6.58 LM6: --no-fm 隔离失败 rc=%d cnt=%s act=%r' % (rc_off, c2, act2))
    print('Gate6.58 LM6 全开=%s 关fm=%s' % (c, c2))
    # 负例：r1（实参寄存器）/ r3（callee-saved）调用后不得判死
    for nm, body in (
        ('r1 参寄存器 保守', '_入口:\n    移动 r1, 8\n    乘 r10, r1\n    调系统 5\n    返回\n'),
        ('r3 callee-saved 保守', '_入口:\n    移动 r3, 8\n    乘 r10, r3\n    调系统 5\n    返回\n'),
    ):
        src = os.path.join(w, 'lm5n.asm')
        io.open(src, 'w', encoding='utf-8', newline='\n').write(body)
        o = os.path.join(w, 'lm5n.asm.out')
        rc, out = run([opt, src, '-o', o, '--peep-only'])
        c = counts(out)
        act = active_text(o)
        if rc != 0 or not c or c['sr'] != 0 or '左移' in act or '乘 r10' not in act:
            bad.append('Gate6.58 负例(%s): rc=%d cnt=%s act=%r' % (nm, rc, c, act))
        ra, _ = run([ASM, o, '-o', os.path.join(w, 'lm5n.exe')])
        if ra != 0:
            bad.append('Gate6.58 负例(%s): asm_zh 失败 rc=%d' % (nm, ra))
    print('Gate6.58 负例 2 项 不折')
    # ===== Gate 6.59：比帧折 活性 扩 g6寄死 备选（类46 同 --no-cm）=====
    bjg1 = '_入口:\n    取帧32 r0, [rbp-8]\n    测试 r0, r0\n    跳转 .Lg1\n.Lg0:\n    跳转 .Lg1\n.Lg1:\n    移动 r0, 5\n    返回\n'
    src = os.path.join(w, 'bjg1.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(bjg1)
    o = os.path.join(w, 'bjg1.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out); act = active_text(o)
    if rc != 0 or not c or c['cm'] != 1 or '比帧立32 [rbp-8], 0' not in act or '取帧32 r0, [rbp-8]' in act or '测试 r0, r0' in act:
        bad.append('Gate6.59 BJG1: rc=%d cnt=%s act=%r' % (rc, c, act))
    ra, _ = run([ASM, o, '-o', os.path.join(w, 'bjg1.exe')])
    if ra != 0:
        bad.append('Gate6.59 BJG1: asm_zh 汇编失败 rc=%d' % ra)
    o_off = os.path.join(w, 'bjg1.nocm.asm')
    rc_off, out_off = run([opt, src, '-o', o_off, '--peep-only', '--no-cm'])
    c2 = counts(out_off); act2 = active_text(o_off)
    if rc_off != 0 or not c2 or c2['cm'] != 0 or '取帧32 r0, [rbp-8]' not in act2:
        bad.append('Gate6.59 BJG1: --no-cm 隔离失败 rc=%d cnt=%s act=%r' % (rc_off, c2, act2))
    print('Gate6.59 BJG1 全开=%s 关cm=%s' % (c, c2))
    bjg2 = '_入口:\n    取帧32 r0, [rbp-8]\n    测试 r0, r0\n    跳转 .Lh1\n.Lh0:\n    跳转 .Lh1\n.Lh1:\n    加64 r1, r0\n    返回\n'
    src = os.path.join(w, 'bjg2.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(bjg2)
    o = os.path.join(w, 'bjg2.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out); act = active_text(o)
    if rc != 0 or not c or c['cm'] != 0 or '取帧32 r0, [rbp-8]' not in act or '测试 r0, r0' not in act:
        bad.append('Gate6.59 BJG2: rc=%d cnt=%s act=%r' % (rc, c, act))
    ra, _ = run([ASM, o, '-o', os.path.join(w, 'bjg2.exe')])
    if ra != 0:
        bad.append('Gate6.59 BJG2: asm_zh 汇编失败 rc=%d' % ra)
    print('Gate6.59 BJG2 负例 不折')
    # ===== Gate 6.60：装填合 活性 扩 g6寄死 备选（BJT1 正例 / BJT2 负例）=====
    bjt1 = '_入口:\n    移动 r0, 1\n    存静32 [rip+100], eax\n    跳转 .Lq1\n.Lq0:\n    跳转 .Lq1\n.Lq1:\n    移动 r0, 5\n    返回\n'
    src = os.path.join(w, 'bjt1.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(bjt1)
    o = os.path.join(w, 'bjt1.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out); act = active_text(o)
    if rc != 0 or not c or c['ef'] != 1 or '存静立32 [rip+100], 1' not in act or '存静32 [rip+100], eax' in act:
        bad.append('Gate6.60 BJT1: rc=%d cnt=%s act=%r' % (rc, c, act))
    ra, _ = run([ASM, o, '-o', os.path.join(w, 'bjt1.exe')])
    if ra != 0:
        bad.append('Gate6.60 BJT1: asm_zh 汇编失败 rc=%d' % ra)
    o_off = os.path.join(w, 'bjt1.noef.asm')
    rc_off, out_off = run([opt, src, '-o', o_off, '--peep-only', '--no-ef'])
    c2 = counts(out_off); act2 = active_text(o_off)
    if rc_off != 0 or not c2 or c2['ef'] != 0 or '存静32 [rip+100], eax' not in act2:
        bad.append('Gate6.60 BJT1: --no-ef 隔离失败 rc=%d cnt=%s act=%r' % (rc_off, c2, act2))
    print('Gate6.60 BJT1 全开=%s 关ef=%s' % (c, c2))
    bjt2 = '_入口:\n    移动 r0, 1\n    存静32 [rip+100], eax\n    跳转 .Lr1\n.Lr0:\n    跳转 .Lr1\n.Lr1:\n    加64 r1, r0\n    返回\n'
    src = os.path.join(w, 'bjt2.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(bjt2)
    o = os.path.join(w, 'bjt2.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out); act = active_text(o)
    if rc != 0 or not c or c['ef'] != 0 or '存静立32' in act or '存静32 [rip+100], eax' not in act:
        bad.append('Gate6.60 BJT2: rc=%d cnt=%s act=%r' % (rc, c, act))
    ra, _ = run([ASM, o, '-o', os.path.join(w, 'bjt2.exe')])
    if ra != 0:
        bad.append('Gate6.60 BJT2: asm_zh 汇编失败 rc=%d' % ra)
    print('Gate6.60 BJT2 负例 不折')
    # ===== Gate 6.61：纯写名 补全 显式寄存器目的载入族（BJF1/BJF2 + BJE1/BJE2）=====
    bjf1 = ('_入口:\n    取栈64 r0, [rsp+0]\n    移64 r8, r0\n    移32 r10, r8\n    移64 r9, r2\n'
            '.Lx:\n    测试 r10, r10\n    为零跳 .Ly\n    读字节 r0, [r9]\n    跳转 .Lx\n.Ly:\n    移动 r0, 0\n    返回\n')
    src = os.path.join(w, 'bjf1.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(bjf1)
    o = os.path.join(w, 'bjf1.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out); act = active_text(o)
    if rc != 0 or not c or c['fm'] != 1 or '取栈64 r8, [rsp+0]' not in act or '取栈64 r0, [rsp+0]' in act:
        bad.append('Gate6.61 BJF1: rc=%d cnt=%s act=%r' % (rc, c, act))
    ra, _ = run([ASM, o, '-o', os.path.join(w, 'bjf1.exe')])
    if ra != 0:
        bad.append('Gate6.61 BJF1: asm_zh 汇编失败 rc=%d' % ra)
    o_off = os.path.join(w, 'bjf1.nofm.asm')
    rc_off, out_off = run([opt, src, '-o', o_off, '--peep-only', '--no-fm'])
    c2 = counts(out_off); act2 = active_text(o_off)
    if rc_off != 0 or not c2 or c2['fm'] != 0 or '取栈64 r0, [rsp+0]' not in act2 or '移64 r8, r0' not in act2:
        bad.append('Gate6.61 BJF1: --no-fm 隔离失败 rc=%d cnt=%s act=%r' % (rc_off, c2, act2))
    print('Gate6.61 BJF1 全开=%s 关fm=%s' % (c, c2))
    bjf2 = ('_入口:\n    取栈64 r0, [rsp+0]\n    移64 r8, r0\n    移32 r10, r8\n    移64 r9, r2\n'
            '.Lx:\n    测试 r10, r10\n    为零跳 .Ly\n    加64 r1, r0\n    跳转 .Lx\n.Ly:\n    移动 r0, 0\n    返回\n')
    src = os.path.join(w, 'bjf2.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(bjf2)
    o = os.path.join(w, 'bjf2.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out); act = active_text(o)
    if rc != 0 or not c or c['fm'] != 0 or '取栈64 r0, [rsp+0]' not in act or '移64 r8, r0' not in act:
        bad.append('Gate6.61 BJF2: rc=%d cnt=%s act=%r' % (rc, c, act))
    ra, _ = run([ASM, o, '-o', os.path.join(w, 'bjf2.exe')])
    if ra != 0:
        bad.append('Gate6.61 BJF2: asm_zh 汇编失败 rc=%d' % ra)
    print('Gate6.61 BJF2 负例 不折')
    bje1 = '_入口:\n    移动 r0, 42\n    比较 r1, r0\n    读字节 r0, [r9]\n    返回\n'
    src = os.path.join(w, 'bje1.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(bje1)
    o = os.path.join(w, 'bje1.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out); act = active_text(o)
    if rc != 0 or not c or c['ef'] != 1 or '比较32 r1, 42' not in act or '比较 r1, r0' in act:
        bad.append('Gate6.61 BJE1: rc=%d cnt=%s act=%r' % (rc, c, act))
    ra, _ = run([ASM, o, '-o', os.path.join(w, 'bje1.exe')])
    if ra != 0:
        bad.append('Gate6.61 BJE1: asm_zh 汇编失败 rc=%d' % ra)
    o_off = os.path.join(w, 'bje1.noef.asm')
    rc_off, out_off = run([opt, src, '-o', o_off, '--peep-only', '--no-ef'])
    c2 = counts(out_off); act2 = active_text(o_off)
    if rc_off != 0 or not c2 or c2['ef'] != 0 or '比较 r1, r0' not in act2 or '比较32 r1, 42' in act2:
        bad.append('Gate6.61 BJE1: --no-ef 隔离失败 rc=%d cnt=%s act=%r' % (rc_off, c2, act2))
    print('Gate6.61 BJE1 全开=%s 关ef=%s' % (c, c2))
    bje2 = '_入口:\n    移动 r0, 42\n    比较 r1, r0\n    读字节 r0, [r0]\n    返回\n'
    src = os.path.join(w, 'bje2.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(bje2)
    o = os.path.join(w, 'bje2.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out); act = active_text(o)
    if rc != 0 or not c or c['ef'] != 0 or '比较 r1, r0' not in act or '比较32 r1, 42' in act:
        bad.append('Gate6.61 BJE2: rc=%d cnt=%s act=%r' % (rc, c, act))
    ra, _ = run([ASM, o, '-o', os.path.join(w, 'bje2.exe')])
    if ra != 0:
        bad.append('Gate6.61 BJE2: asm_zh 汇编失败 rc=%d' % ra)
    print('Gate6.61 BJE2 负例 不折')
    # ===== Gate 6.62：载重扫 —— 64 位 帧/栈 同址载入 CSE（类47，--no-lc）=====
    blc1 = ('_入口:\n    取栈64 r1, [rsp+8]\n    取栈64 r0, [rsp+0]\n    移64 r2, r0\n'
            '    取栈64 r1, [rsp+8]\n    取栈64 r2, [rsp+0]\n    加64 r1, r2\n    移64 r0, r1\n    返回\n')
    src = os.path.join(w, 'blc1.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(blc1)
    o = os.path.join(w, 'blc1.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out); act = active_text(o)
    if rc != 0 or not c or c['lc'] != 2 or act.count('取栈64 r1, [rsp+8]') != 1 or act.count('取栈64 r2, [rsp+0]') != 1:
        bad.append('Gate6.62 BLC1: rc=%d cnt=%s act=%r' % (rc, c, act))
    ra, _ = run([ASM, o, '-o', os.path.join(w, 'blc1.exe')])
    if ra != 0:
        bad.append('Gate6.62 BLC1: asm_zh 汇编失败 rc=%d' % ra)
    o_off = os.path.join(w, 'blc1.nolc.asm')
    rc_off, out_off = run([opt, src, '-o', o_off, '--peep-only', '--no-lc'])
    c2 = counts(out_off); act2 = active_text(o_off)
    if rc_off != 0 or not c2 or c2['lc'] != 0 or act2.count('取栈64 r1, [rsp+8]') != 2 or act2.count('取栈64 r2, [rsp+0]') != 2:
        bad.append('Gate6.62 BLC1: --no-lc 隔离失败 rc=%d cnt=%s act=%r' % (rc_off, c2, act2))
    print('Gate6.62 BLC1 全开=%s 关lc=%s' % (c, c2))
    blc2 = '_入口:\n    取栈64 r1, [rsp+8]\n    移动 r1, 3\n    取栈64 r1, [rsp+8]\n    加64 r0, r1\n    返回\n'
    src = os.path.join(w, 'blc2.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(blc2)
    o = os.path.join(w, 'blc2.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out); act = active_text(o)
    if rc != 0 or not c or c['lc'] != 0 or act.count('取栈64 r1, [rsp+8]') != 2:
        bad.append('Gate6.62 BLC2: rc=%d cnt=%s act=%r' % (rc, c, act))
    ra, _ = run([ASM, o, '-o', os.path.join(w, 'blc2.exe')])
    if ra != 0:
        bad.append('Gate6.62 BLC2: asm_zh 汇编失败 rc=%d' % ra)
    print('Gate6.62 BLC2 负例 不折')
    blc3 = '_入口:\n    取栈64 r1, [rsp+8]\n    取栈64 r1, [rsp+0]\n    移64 r0, r1\n    返回\n'
    src = os.path.join(w, 'blc3.asm')
    io.open(src, 'w', encoding='utf-8', newline='\n').write(blc3)
    o = os.path.join(w, 'blc3.all.asm')
    rc, out = run([opt, src, '-o', o, '--peep-only'])
    c = counts(out); act = active_text(o)
    if rc != 0 or not c or c['lc'] != 0 or '取栈64 r1, [rsp+8]' not in act:
        bad.append('Gate6.62 BLC3: rc=%d cnt=%s act=%r' % (rc, c, act))
    ra, _ = run([ASM, o, '-o', os.path.join(w, 'blc3.exe')])
    if ra != 0:
        bad.append('Gate6.62 BLC3: asm_zh 汇编失败 rc=%d' % ra)
    print('Gate6.62 BLC3 负例 不折')
    # Gate 6.5: peep 链（窥环提）与全通道链（LSP）的 loopsum 循环有效指令序列必须一致
    # （同一份 环提核；机器码字节级相同 —— bench 的 optfull 不再必然快于 peep，差值属布局对齐）
    def loop_seq(path):
        out = []
        on = False
        for l in active_text(path).splitlines():
            s = l.strip()
            if s == '.L3361:':
                on = True
                continue
            if on and s == '.L3362:':
                break
            if on and l.startswith('    ') and s:
                out.append(l.rstrip())
        return out
    lp_peep = os.path.join(w, 'ls.opt.asm')
    lp_full = os.path.join(w, 'lsm.full.asm')
    if os.path.exists(lp_peep) and os.path.exists(lp_full):
        q1 = loop_seq(lp_peep)
        q2 = loop_seq(lp_full)
        if not q1 or q1 != q2:
            bad.append('Gate6.5: peep/full loopsum 循环有效指令序列不一致 peep=%r full=%r' % (q1, q2))
        else:
            print('loopsum 循环有效指令序列 peep==full (%d 条)' % len(q1))

    # C 探针端到端：默认直编 vs peep 链（新优化器）
    pc = os.path.join(w, 'probe.c')
    io.open(pc, 'w', encoding='utf-8', newline='\n').write(PROBE_C)
    off_exe = os.path.join(w, 'probe_off.exe')
    rc, out = run([cc, pc, '-o', off_exe], w)
    if rc != 0:
        bad.append('C 探针: 默认直编失败 rc=%d' % rc)
    else:
        r1 = subprocess.run([off_exe], capture_output=True, timeout=60)
        o1 = (r1.stdout or b'').decode('utf-8', 'replace').strip()
        asmout = os.path.join(w, 'probe_s.asm')
        rc, out = run([cc, pc, '-S', '--no-meta', '-o', asmout], w)
        txt = asmout + '.asm'
        if rc != 0 or not os.path.exists(txt):
            bad.append('C 探针: -S --no-meta 失败 rc=%d' % rc)
        else:
            optout = os.path.join(w, 'probe.opt.asm')
            rc2, out2 = run([opt, txt, '-o', optout, '--peep-only'])
            pc_exe = os.path.join(w, 'probe_peep.exe')
            ra, oa = run([ASM, optout, '-o', pc_exe]) if rc2 == 0 else (1, b'')
            if rc2 != 0 or ra != 0:
                bad.append('C 探针: peep 链编译/汇编失败 opt_rc=%d asm_rc=%d' % (rc2, ra))
            else:
                r2 = subprocess.run([pc_exe], capture_output=True, timeout=60)
                o2 = (r2.stdout or b'').decode('utf-8', 'replace').strip()
                want = 'G6 157 3 3500 124456809'
                if r2.returncode != 0 or o1 != want or o2 != want:
                    bad.append('C 探针: 输出不符 rc2=%s off=%r peep=%r want=%r' % (
                        r2.returncode, o1, o2, want))
                else:
                    print('C 探针: off=%s peep=%s' % (o1, o2))

    if bad:
        print('[RED] Gate 6 判据:')
        for b in bad:
            print('  - ' + b)
        return 1
    print('== Gate 6 -O1 保守中端 pass 窗口 判据: PASS（22 pass 独立开关 + 互不重叠 + 反证回退 + 负例 + 真实产物运行 + C 探针对拍）==')
    return 0


if __name__ == '__main__':
    sys.exit(main())
