// @EXPECTED err:A6006
// @EXPECTED compile_fail
/* D2 distinct trigger form (for1) for A6006 (2026-12-19) */
#include <stdio.h>
 
判别 形状 于 { 圆(v), 方 };
函数 整 主(空) {
遍 (整 循次 = 0; 循次 < 1; 循次++) {

    构 形状 s; s.tag = 形状_圆; s.p0 = 5;
    整 x = 0;
    解构(x) = s;           
    返 0;

    }
    返 0;
}
