// @EXPECTED err:A6014
// @EXPECTED compile_fail
/* D2 distinct trigger form (if1) for A6014 (2026-12-19) */
类型 点 = 构 { 整 x; 整 y; };

整 主(空) {
若 (1) {

    判别 坐标 于 { 原点(点 v) };
    返 0;

    }
    返 0;
}
