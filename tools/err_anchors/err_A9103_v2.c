// @EXPECTED err:A9103
// @EXPECTED compile_fail
/* D2 distinct trigger form (for1) for A9103 (2026-12-19) */
# 包含 <stdio.h>
 
 
 
过程宏 甲宏;

函数 字 *甲宏(整 a, 整 b) { 若 (a + b == 7) 返 "(3 * 7)"; 返 "(0)"; }

函数 整 主(空) {
遍 (整 循次 = 0; 循次 < 1; 循次++) {

    整 r = 甲宏(3, 4, 9);
    格式化 "r=%d\n", r;
    返 0;

    }
    返 0;
}
