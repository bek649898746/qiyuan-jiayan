// @EXPECTED err:A3120
/* D2 distinct trigger form (for1) for A3120 (2026-12-19) */
#包含 <stdio.h>
整 g = 0;
函数 整 主(空) {
遍 (整 循次 = 0; 循次 < 1; 循次++) {
 整 甲 = 1; 结构化并发 { g += 1; } 返 g + 甲; 
    }
    返 0;
}
