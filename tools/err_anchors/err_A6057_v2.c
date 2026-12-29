// @EXPECTED err:A6057
// @EXPECTED compile_fail
/* D2 distinct trigger form (special) for A6057 (2026-12-19) */
结构体 甲 { 整 a; 整 b; };
析构 甲, 未定义甲, 未定义乙;
函数 整 主(空) { 返 0; }
