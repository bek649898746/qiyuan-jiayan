// @EXPECTED err:A6039
// @EXPECTED compile_fail
/* D2 distinct trigger form (if1) for A6039 (2026-12-19) */
函数 整 主(空) {
若 (1) {

    整 x = 转 整();
    格式化 "E %d\n", x;
    返 0;

    }
    返 0;
}
