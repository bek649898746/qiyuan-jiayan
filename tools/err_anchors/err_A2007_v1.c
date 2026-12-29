// @EXPECTED err:A2007
// @EXPECTED compile_fail
/* D2 distinct trigger form (if1) for A2007 (2026-12-19) */
# 包含 <stdio.h>
 
构 小S { 整 a; };
构 大S { 整 b; 整 c; 整 d; 整 e; };
构 容S { 构 小S 内; };

函数 整 主(空) {
若 (1) {

    构 容S c;
    构 大S y; y.b = 1; y.c = 2; y.d = 3; y.e = 4;
    c.内 = y;
    格式化 "%d\n", c.内.a;
    返 0;

    }
    返 0;
}
