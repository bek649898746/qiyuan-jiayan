// @EXPECTED err:A3002
/* D2 distinct trigger form (if1) for A3002 (2026-12-19) */
#包含 <stdio.h>
函数 整 主(空) {
若 (1) {
 整 x = 7; 可变借用 x; 可变借用 x; 返 0; 
    }
    返 0;
}
