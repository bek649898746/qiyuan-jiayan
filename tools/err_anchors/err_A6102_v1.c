// @EXPECTED err:A6102
// @EXPECTED compile_fail
/* D2 distinct trigger form (if1) for A6102 (2026-12-19) */
#包含 <stdio.h>
 
 
 
函数 整 主(空) {
若 (1) {

    整 x = 0;
    择 (14) { 例 7*: x = 1; 断; 缺: x = 0; }
    返 x;

    }
    返 0;
}
