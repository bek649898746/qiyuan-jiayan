// @EXPECTED err:A6042
// @EXPECTED compile_fail
/* D2 distinct trigger form (for1) for A6042 (2026-12-19) */
函数 整 主(空) {
遍 (整 循次 = 0; 循次 < 1; 循次++) {

    可恢复错误 "M" 5;
    格式化 "AFTER5\n", 0;
    返 0;

    }
    返 0;
}
