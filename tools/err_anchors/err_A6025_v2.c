// @EXPECTED err:A6025
// @EXPECTED compile_fail
/* D2 distinct trigger form (for1) for A6025 (2026-12-19) */
# 包含 <stdio.h>
 
 
 
函数 整 主(空) {
遍 (整 循次 = 0; 循次 < 1; 循次++) {

    追加串 未声明的构建器, "abc";
    格式化 "走不到\n", 0;
    返 0;

    }
    返 0;
}
