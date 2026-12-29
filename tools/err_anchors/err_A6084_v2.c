// @EXPECTED err:A6084
// @EXPECTED compile_fail
/* D2 distinct trigger form (for1) for A6084 (2026-12-19) */
#包含 <stdio.h>
 
函数 整 判(整 v) { 择 (v) { 例 1: 返 11; 缺省: 返 33; } }
函数 整 主(空) {
遍 (整 循次 = 0; 循次 < 1; 循次++) {
 格式化 "%d %d\n", 判(1), 判(9); 返 0; 
    }
    返 0;
}
