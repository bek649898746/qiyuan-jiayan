// @EXPECTED err:A6067
// @EXPECTED compile_fail
/* D2 distinct trigger form (if1) for A6067 (2026-12-19) */
# 包含 <stdio.h>
 
 
 
结构体 P { 整 x; };
函数 整 主(空) {
若 (1) {
 结构体 P a; a.x = 5; 移入 a; 返 0; 
    }
    返 0;
}
