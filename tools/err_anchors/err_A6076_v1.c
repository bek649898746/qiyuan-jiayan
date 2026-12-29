// @EXPECTED err:A6076
// @EXPECTED compile_fail
/* D2 distinct trigger form (if1) for A6076 (2026-12-19) */
#包含 <stdio.h>
 
函数 整 主(空) {
若 (1) {

    整 x = 执行 无此效应;
    格式化 "%d\n", x;
    返 0;

    }
    返 0;
}
