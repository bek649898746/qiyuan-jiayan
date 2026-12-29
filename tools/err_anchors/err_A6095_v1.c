// @EXPECTED err:A6095
// @EXPECTED compile_fail
/* D2 distinct trigger form (if1) for A6095 (2026-12-19) */
#包含 <stdio.h>
 
整 变量 = 0;
函数 整 主(空) {
若 (1) {

    futex 等待(&变量);
    格式化 "NEVER\n", 0;
    返 0;

    }
    返 0;
}
