// @EXPECTED err:A2005
// @EXPECTED compile_fail
/* D2 distinct trigger form (special) for A2005 (2026-12-19) */
构 甲型 { 整 a; };
构 乙型 { 整 b; 整 c; };
函数 构 甲型 取甲(空) { 构 乙型 q; q.b = 7; q.c = 8; 返 q; }
函数 整 主(空) { 返 0; }
