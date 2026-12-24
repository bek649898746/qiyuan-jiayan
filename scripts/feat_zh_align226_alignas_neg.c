// @EXPECTED compile_fail
// @EXPECTED err:A9001
#包含 <stdio.h>
/* 族11 #226 对齐控制 负锚 (家族11 深度补 · 2026-12-19): C11 `_Alignas(6)` 非 2 的幂 ——
   修复前 词法器 同样 静默 接受 (发射 直联 6); 修复后 A9001 拒绝。 */
_Alignas(6) 整 y = 2;
函数 整 主(空) { 格式化 "NEVER %d\n", y; 返 0; }
