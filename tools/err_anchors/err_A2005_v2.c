// @EXPECTED err:A2005
// @EXPECTED compile_fail
/* D2 distinct trigger form (special) for A2005 (2026-12-19) */
构 庚型 { 整 a; };
构 辛型 { 字 b; };
函数 构 庚型 取庚(空) { 构 辛型 q; q.b = 3; 返 q; }
函数 整 主(空) { 返 0; }
