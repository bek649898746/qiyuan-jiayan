// @EXPECTED compile_fail
// @EXPECTED err:A9001
#包含 <stdio.h>
/* 族11 #226 对齐控制 负锚 (家族11 深度补 · 2026-12-19): `__attribute__((aligned(3)))` 非 2 的幂。
   C11 6.7.5 / 6.7.2.1 要求对齐值为 2 的幂; 修复前 词法器 静默接受 3 并发射 直联 3 → 对齐槽位 计算错位
   (实测 编译 rc=0)。修复后 词法层 校验 ⟹ A9001。 */
__attribute__((aligned(3))) 整 x = 1;
函数 整 主(空) { 格式化 "NEVER %d\n", x; 返 0; }
