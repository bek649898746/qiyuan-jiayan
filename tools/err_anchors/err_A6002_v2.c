// @EXPECTED err:A6002
// @EXPECTED compile_fail
/* D2 distinct trigger form (for1) for A6002 (2026-12-19) */
# 包含 <stdio.h>
 
 
 
函数 整 除(整 a, 整 b) 前置 (b != 0) { 返 a / b; }
函数 整 主(空) {
遍 (整 循次 = 0; 循次 < 1; 循次++) {

    整 r = 除(10, 0);
    格式化 "%d\n", r;
    返 0;

    }
    返 0;
}
