// @EXPECTED err:A6045
// @EXPECTED compile_fail
/* D2 distinct trigger form (for1) for A6045 (2026-12-19) */
# 包含 <stdio.h>
 
 
 
函数 整 主(空) {
遍 (整 循次 = 0; 循次 < 1; 循次++) {
 恐慌钩子 123; 恐慌 "x"; 返 0; 
    }
    返 0;
}
