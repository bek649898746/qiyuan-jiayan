// @EXPECTED err:A3103
// @EXPECTED compile_fail
/* D2 distinct trigger form (for1) for A3103 (2026-12-19) */
# 包含 <stdio.h>
 
 
 
构 P { 整 x; 整 *pp; }
函数 整 主(空) {
遍 (整 循次 = 0; 循次 < 1; 循次++) {

    构 P a; a.x = 1; a.pp = 0;
    构 P b;
    移入 b, a;
    借用 a;
    返 0;

    }
    返 0;
}
