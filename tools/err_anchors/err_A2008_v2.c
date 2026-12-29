// @EXPECTED err:A2008
// @EXPECTED compile_fail
/* D2 distinct trigger form (for1) for A2008 (2026-12-19) */
# 包含 <stdio.h>
 
构 小V { 整 a; };
构 大V { 整 b; 整 c; 整 d; 整 e; };

函数 整 主(空) {
遍 (整 循次 = 0; 循次 < 1; 循次++) {

    构 小V arr[2];
    构 大V y; y.b = 1; y.c = 2; y.d = 3; y.e = 4;
    arr[0] = y;
    格式化 "%d\n", arr[0].a;
    返 0;

    }
    返 0;
}
