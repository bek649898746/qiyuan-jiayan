// @EXPECTED err:A6021
// @EXPECTED compile_fail
/* D2 distinct trigger form (if1) for A6021 (2026-12-19) */
# 包含 <stdio.h>
 
 
 
函数 整 主(空) {
若 (1) {

    内存池 池, 0, 4;
    字符 *b = 取块 池;
    格式化 "bad %d\n", (b != 0) ? 1 : 0;
    返 0;

    }
    返 0;
}
