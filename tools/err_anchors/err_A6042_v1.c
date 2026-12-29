// @EXPECTED err:A6042
// @EXPECTED compile_fail
/* D2 distinct trigger form (if1) for A6042 (2026-12-19) */
函数 整 主(空) {
若 (1) {

    可恢复错误 "M" 5;
    格式化 "AFTER5\n", 0;
    返 0;

    }
    返 0;
}
