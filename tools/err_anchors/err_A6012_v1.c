// @EXPECTED err:A6012
// @EXPECTED compile_fail
/* D2 distinct trigger form (special) for A6012 (2026-12-19) */
结构体 点 { 整 x; 整 y; };
判别 形 于 { 空无(), 折(点 **pp) };
函数 整 主(空) { 返 0; }
