// @EXPECTED err:A6034
// @EXPECTED compile_fail
/* D2 distinct trigger form (if1) for A6034 (2026-12-19) */
函数 整 取(整 x) {
    择 (x) {
        例 @ : 返 1;
        其他: 返 0;
    }
    返 0;
}
函数 整 主(空) {
若 (1) {
 返 取(5); 
    }
    返 0;
}
