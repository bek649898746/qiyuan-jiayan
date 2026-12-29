// @EXPECTED err:A6079
// @EXPECTED compile_fail
/* D2 distinct trigger form (if1) for A6079 (2026-12-19) */
#包含 <stdio.h>
 
函数 整 主(空) {
若 (1) {

    整 g = 0;
    生成(g);
    格式化 "%d\n", g;
    返 0;

    }
    返 0;
}
