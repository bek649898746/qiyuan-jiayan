// @EXPECTED err:A9102
// @EXPECTED compile_fail
/* D2 distinct trigger form (for1) for A9102 (2026-12-19) */
# 包含 <stdio.h>
 
 
 
函数 字 *造(空) { 返 "@"; }
过程宏 造;
函数 整 主(空) {
遍 (整 循次 = 0; 循次 < 1; 循次++) {

    造();
    返 0;

    }
    返 0;
}
