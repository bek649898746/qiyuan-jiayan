// @EXPECTED err:A6024
// @EXPECTED compile_fail
/* D2 distinct trigger form (if1) for A6024 (2026-12-19) */
# 包含 <stdio.h>
 
 
 
函数 整 主(空) {
若 (1) {

    断 不存在的标签, 5;
    格式化 "走不到\n", 0;
    返 0;

    }
    返 0;
}
