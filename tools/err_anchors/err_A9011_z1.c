// @EXPECTED err:A9011
/* D2 distinct trigger form (if1) for A9011 (2026-12-19) */
函数 整 主(空) {
若 (1) {
 数据流 整 甲 = 甲 + 1; 格式化 "DF %d\n", 甲; 返 0; 
    }
    返 0;
}
