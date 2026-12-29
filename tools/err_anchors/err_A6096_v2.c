// @EXPECTED err:A6096
// @EXPECTED compile_fail
/* D2 distinct trigger form (for1) for A6096 (2026-12-19) */
#包含 <stdio.h>
 
调用约定 整 丙(整 x) { 返 x + 3; }
函数 整 主(空) {
遍 (整 循次 = 0; 循次 < 1; 循次++) {

    格式化 "NEVER \n", 0;
    返 0;

    }
    返 0;
}
