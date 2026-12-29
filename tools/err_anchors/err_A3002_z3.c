// @EXPECTED err:A3002
/* D2 distinct trigger form (helper) for A3002 (2026-12-19) */
#包含 <stdio.h>
函数 整 避甲(空) {
 可变借用 p; 可变借用 p; 返 0; 
}
函数 整 主(空) { 返 避甲(); }

