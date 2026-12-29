// @EXPECTED err:A6151
/* D2 distinct trigger form (helper) for A6151 (2026-12-19) */
#包含 <stdio.h>
#define S "abc" xyz
函数 整 避甲(空) {
 格式化 "%s\n", S; 返 0; 
}
函数 整 主(空) { 返 避甲(); }

