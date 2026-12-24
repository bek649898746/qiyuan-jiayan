// @EXPECTED exit:1
#包含 <stdio.h>
/* 族10 #215 负锚 (运行时 fail-closed · 家族10 深度补 · 2026-12-19): 直接 调用 生成器 函数 (`序列(0)`)
   而 未 经 `生成()/下一个()` 在 fiber 中 步进。
   修复前: 编译 rc=0, 运行时 __gen_yield_v 执行 SwitchToFiber(空) → 0xC0000005 崩 (无诊断)。
   修复后: 运行时 守卫 检测 无 活跃 fiber ⟹ stderr `[GEN] 产出/等候: 只能在 生成器/异步 fiber 内调用` + exit(1)。 */
函数 整 序列(空 *ctx) {
    产出 7;
    返 0;
}
函数 整 主(空) {
    整 r = 序列(0);
    格式化 "NEVER %d\n", r;
    返 0;
}
