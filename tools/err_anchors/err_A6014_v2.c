// @EXPECTED err:A6014
// @EXPECTED compile_fail
/* D2 distinct trigger form (for1) for A6014 (2026-12-19) */
类型 点 = 构 { 整 x; 整 y; };

整 主(空) {
遍 (整 循次 = 0; 循次 < 1; 循次++) {

    判别 坐标 于 { 原点(点 v) };
    返 0;

    }
    返 0;
}
