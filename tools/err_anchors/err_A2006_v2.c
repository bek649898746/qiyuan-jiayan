// @EXPECTED err:A2006
// @EXPECTED compile_fail
/* D2 distinct trigger form (for1) for A2006 (2026-12-19) */
# 包含 <stdio.h>
 
构 小R { 整 a; };
构 大R { 整 b; 整 c; 整 d; 整 e; };

函数 空 收R(构 小R p) { 格式化 "%d\n", p.a; }

函数 整 主(空) {
遍 (整 循次 = 0; 循次 < 1; 循次++) {

    构 大R y; y.b = 1; y.c = 2; y.d = 3; y.e = 4;
    收R(y);
    返 0;

    }
    返 0;
}
