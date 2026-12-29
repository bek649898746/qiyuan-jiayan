// @EXPECTED err:A6096
// @EXPECTED compile_fail
/* D2 distinct trigger form (if1) for A6096 (2026-12-19) */
#包含 <stdio.h>
 
调用约定 整 丙(整 x) { 返 x + 3; }
函数 整 主(空) {
若 (1) {

    格式化 "NEVER \n", 0;
    返 0;

    }
    返 0;
}
