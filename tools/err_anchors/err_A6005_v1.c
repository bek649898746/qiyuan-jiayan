// @EXPECTED err:A6005
// @EXPECTED compile_fail
/* D2 distinct trigger form (special) for A6005 (2026-12-19) */
构 内部 { 字 *p; 整 v; };
构 内部 取件(整 n) { 构 内部 x; x.p = 0; x.v = n; 返回 (x, n - 1); }
函数 整 主(空) { 返 0; }
