// @EXPECTED err:A6048
// @EXPECTED compile_fail
/* D2 distinct trigger form (if1) for A6048 (2026-12-19) */
# 包含 <stdio.h>
 
 
 
函数 整 主(空) {
若 (1) {
 整 x = 5; 范围 x 于 10 到 1; 格式化 "R %d\n", x; 返 0; 
    }
    返 0;
}
