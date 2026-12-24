// @EXPECTED compile_fail
// @EXPECTED err:A9001
#包含 <stdio.h>
/* 机制 #94 布局确定性 负锚: 非法对齐值 `__attribute__((aligned(3)))` 非 2 的幂 → A9001；
   防止非法对齐 静默 进入布局计算 导致 偏移/尺寸 不确定。 */
__attribute__((aligned(3))) 构 坏布局 { 整 a; };
函数 整 主(空) { 返 0; }
