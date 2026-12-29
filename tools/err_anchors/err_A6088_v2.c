// @EXPECTED err:A6088
// @EXPECTED compile_fail
/* D2 distinct trigger form (for1) for A6088 (2026-12-19) */
#包含 <stdio.h>
 
静 整 读寄存器(整 偏移) { 返 偏移 + 7; }
不安全 读寄存器;
函数 整 主(空) {
遍 (整 循次 = 0; 循次 < 1; 循次++) {

    整 甲 = 读寄存器(0);
    格式化 "%d\n", 甲;
    返 0;

    }
    返 0;
}
