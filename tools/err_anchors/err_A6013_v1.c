// @EXPECTED err:A6013
// @EXPECTED compile_fail
/* D2 distinct trigger form (special) for A6013 (2026-12-19) */
结构体 点 { 整 x; 整 y; };
判别 形 于 { 空无(), 折(点 v) };
函数 整 主(空) { 返 0; }
