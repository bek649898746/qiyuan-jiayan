// @EXPECTED err:A3003
// @EXPECTED compile_fail
/* D2 distinct trigger form (for1) for A3003 (2026-12-19) */
# 包含 <stdio.h>
 
 
 
函数 整 主(空) {
遍 (整 循次 = 0; 循次 < 1; 循次++) {

    整 x = 10;
    可变借用 x;
    借用 x;
    格式化 "PASS\n", 0;
    返 0;

    }
    返 0;
}
