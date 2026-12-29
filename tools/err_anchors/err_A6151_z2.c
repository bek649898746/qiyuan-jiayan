// @EXPECTED err:A6151
/* D2 distinct trigger form (for1) for A6151 (2026-12-19) */
#包含 <stdio.h>
#define S "abc" + 5
函数 整 主(空) {
遍 (整 循次 = 0; 循次 < 1; 循次++) {
 格式化 "%s\n", S; 返 0; 
    }
    返 0;
}
