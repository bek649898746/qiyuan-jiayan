// @EXPECTED err:A6058
// @EXPECTED compile_fail
/* D2 distinct trigger form (if1) for A6058 (2026-12-19) */
# 包含 <stdio.h>
 
 
 
函数 整 主(空) {
若 (1) {
 自动 x; 格式化 "A %d\n", x; 返 0; 
    }
    返 0;
}
