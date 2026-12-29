// @EXPECTED err:A6045
// @EXPECTED compile_fail
/* D2 distinct trigger form (if1) for A6045 (2026-12-19) */
# 包含 <stdio.h>
 
 
 
函数 整 主(空) {
若 (1) {
 恐慌钩子 123; 恐慌 "x"; 返 0; 
    }
    返 0;
}
