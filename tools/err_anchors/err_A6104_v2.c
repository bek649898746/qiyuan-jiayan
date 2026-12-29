// @EXPECTED err:A6104
// @EXPECTED compile_fail
/* D2 distinct trigger form (for1) for A6104 (2026-12-19) */
#包含 <stdio.h>
 
 
 
函数 整 主(空) {
遍 (整 循次 = 0; 循次 < 1; 循次++) {

    整 a[8];
    整 slen = 视图长(a);
    格式化 "%d\n", 长;
    返 0;

    }
    返 0;
}
