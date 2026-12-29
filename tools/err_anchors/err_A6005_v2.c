// @EXPECTED err:A6005
// @EXPECTED compile_fail
/* D2 distinct trigger form (special) for A6005 (2026-12-19) */
构 盒 { 整 a; 整 b; };
构 盒 取盒(整 n) { 构 盒 y; y.a = n; y.b = n * 2; 返回 (y, 1 + 2); }
函数 整 主(空) { 返 0; }
