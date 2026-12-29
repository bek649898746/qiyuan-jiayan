// @EXPECTED err:A6057
// @EXPECTED compile_fail
/* D2 distinct trigger form (special) for A6057 (2026-12-19) */
结构体 乙 { 整 x; };
析构 乙, 未定义甲;
函数 整 主(空) { 返 0; }
