// @EXPECTED err:A6067
// @EXPECTED compile_fail
/* D2 distinct trigger form (for1) for A6067 (2026-12-19) */
# 包含 <stdio.h>
 
 
 
结构体 P { 整 x; };
函数 整 主(空) {
遍 (整 循次 = 0; 循次 < 1; 循次++) {
 结构体 P a; a.x = 5; 移入 a; 返 0; 
    }
    返 0;
}
