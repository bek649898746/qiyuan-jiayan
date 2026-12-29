// @EXPECTED err:A6065
// @EXPECTED compile_fail
/* D2 distinct trigger form (if1) for A6065 (2026-12-19) */
# 包含 <stdio.h>
 
 
 
函数 整 主(空) {
若 (1) {
 整 x = 5; 格式化 "T %d\n", 判类型(x, 123); 返 0; 
    }
    返 0;
}
