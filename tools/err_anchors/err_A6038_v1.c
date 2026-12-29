// @EXPECTED err:A6038
// @EXPECTED compile_fail
/* D2 distinct trigger form (if1) for A6038 (2026-12-19) */
#包含 <stdio.h>
 
 
 
函数 整 主(空) {
若 (1) {

    整 a[8];
    整 *s = a 从 2;
    格式化 "%d\n", s[0];
    返 0;

    }
    返 0;
}
