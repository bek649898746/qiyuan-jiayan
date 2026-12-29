// @EXPECTED err:A6080
// @EXPECTED compile_fail
/* D2 distinct trigger form (if1) for A6080 (2026-12-19) */
#包含 <stdio.h>
 
函数 整 主(空) {
若 (1) {

    双 a = 1e400;
    格式化 "%d\n", (整)(a > 1e308);
    返 0;

    }
    返 0;
}
