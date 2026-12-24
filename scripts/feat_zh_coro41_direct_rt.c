// @EXPECTED exit:1
#包含 <stdio.h>
/* 族10 #215 负锚 (运行时 fail-closed · 家族10 深度补 · 2026-12-19): 直接 调用 含 `让出()` 的 协程 函数,
   未 经 `协程()/步进()` 在 fiber 中 运行。
   修复前: 编译 rc=0, 运行时 __coro_yield 执行 SwitchToFiber(空) → 0xC0000005 崩。
   修复后: 运行时 守卫 检测 !__coro_main_fiber ⟹ `[GEN] 让出(): 只能在 协程/生成器 fiber 内调用` + exit(1)。 */
函数 整 协程体(空 *ctx) {
    让出();
    返 0;
}
函数 整 主(空) {
    整 r = 协程体(0);
    格式化 "NEVER %d\n", r;
    返 0;
}
