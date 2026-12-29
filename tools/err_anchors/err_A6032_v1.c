// @EXPECTED err:A6032
// @EXPECTED compile_fail
/* D2 distinct trigger form (if1) for A6032 (2026-12-19) */
函数 整 取(整 x) 对照 1 ...: 11, 其他: 0;
函数 整 主(空) {
若 (1) {
 返 取(5); 
    }
    返 0;
}
