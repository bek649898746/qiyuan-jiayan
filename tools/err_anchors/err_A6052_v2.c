// @EXPECTED err:A6052
// @EXPECTED compile_fail
/* D2 distinct trigger form (for1) for A6052 (2026-12-19) */
# 包含 <stdio.h>
 
 
 
结构体 盒 { 整 a; 整 b; };
函数 整 主(空) {
遍 (整 循次 = 0; 循次 < 1; 循次++) {
 盒 h; h.a = 1; h.b = 2; 遍 x 于 h { 格式化 "%d\n", x; } 返 0; 
    }
    返 0;
}
