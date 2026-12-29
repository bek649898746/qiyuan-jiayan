// @EXPECTED err:A3002
/* D2 distinct trigger form (for1) for A3002 (2026-12-19) */
#包含 <stdio.h>
函数 整 主(空) {
遍 (整 循次 = 0; 循次 < 1; 循次++) {
 整 y = 1; 可变借用 y; 可变借用 y; 返 0; 
    }
    返 0;
}
