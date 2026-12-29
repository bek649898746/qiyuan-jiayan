// @EXPECTED err:A9003
// @EXPECTED compile_fail
/* D2 distinct trigger form (if1) for A9003 (2026-12-19) */
# 包含 <stdio.h>
 
 
 
函数 整 主(空) {
若 (1) {

    范围 x 于 1 到 10;
    x = 99;
    格式化 "%d\n", x;
    返 0;

    }
    返 0;
}
