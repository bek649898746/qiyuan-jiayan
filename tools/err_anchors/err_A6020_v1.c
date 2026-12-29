// @EXPECTED err:A6020
// @EXPECTED compile_fail
/* D2 distinct trigger form (special) for A6020 (2026-12-19) */
构 甲型 { 整 x; 整 y; }
密封 甲型;
实现 甲型 { 整 甲(整 p) { 返 p; } }
函数 整 主(空) { 返 0; }
