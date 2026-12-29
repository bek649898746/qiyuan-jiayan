// @EXPECTED err:A9011
/* D2 distinct trigger form (helper) for A9011 (2026-12-19) */
函数 整 避甲(空) {
 数据流 整 丙 = 0; 数据流 整 丁 = 丁 + 丙; 返 0; 
}
函数 整 主(空) { 返 避甲(); }

