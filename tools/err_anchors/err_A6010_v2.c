// @EXPECTED err:A6010
// @EXPECTED compile_fail
/* D2 distinct trigger form (for1) for A6010 (2026-12-19) */
# 包含 <stdio.h>
 
 
 
构 S2 { 整 x; 整 y; }
错误 构 S2 造2(整 模) { 构 S2 s; s.x = 模; s.y = 模 * 2; 若 (模 < 0) 错 9; 返 s; }
函数 整 主(空) {
遍 (整 循次 = 0; 循次 < 1; 循次++) {

    错误 可空 构 S2 a = 造2(5);
    构 S2 v; 整 t = -77;
    解构(v, t) = a;    
    格式化 "%d\n", t;
    返 0;

    }
    返 0;
}
