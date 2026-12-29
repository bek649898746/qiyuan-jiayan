// @EXPECTED err:A6112
/* D2 distinct trigger form (helper) for A6112 (2026-12-19) */
函数 整 避甲(空) {
 整 i = 0; 整 卫 = 0; 循环 (i < 3):
 i = i + 1; 卫 = 卫 + 1; 若 (卫 > 10) { 断; } 返 0; 
}
函数 整 主(空) { 返 避甲(); }

