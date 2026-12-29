// @EXPECTED err:A6048
// @EXPECTED compile_fail
/* D2 distinct trigger form (for1) for A6048 (2026-12-19) */
# 包含 <stdio.h>
 
 
 
函数 整 主(空) {
遍 (整 循次 = 0; 循次 < 1; 循次++) {
 整 x = 5; 范围 x 于 10 到 1; 格式化 "R %d\n", x; 返 0; 
    }
    返 0;
}
