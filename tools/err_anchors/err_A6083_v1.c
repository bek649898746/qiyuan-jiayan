// @EXPECTED err:A6083
// @EXPECTED compile_fail
/* D2 distinct trigger form (if1) for A6083 (2026-12-19) */
#包含 <stdio.h>
 
函数 整 主(空) {
若 (1) {

    整 a = 1..10;
    格式化 "A %d\n", a;
    返 0;

    }
    返 0;
}
