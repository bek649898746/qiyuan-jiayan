// @EXPECTED err:A6035
// @EXPECTED compile_fail
/* D2 distinct trigger form (for1) for A6035 (2026-12-19) */
函数 整 主(空) {
遍 (整 循次 = 0; 循次 < 1; 循次++) {

    整 a = 目标架构(1);
    格式化 "BAD %d\n", a;
    返 0;

    }
    返 0;
}
