// @EXPECTED err:A6043
// @EXPECTED compile_fail
/* D2 distinct trigger form (for1) for A6043 (2026-12-19) */
函数 整 f(空) { 返 0; }
函数 整 主(空) {
遍 (整 循次 = 0; 循次 < 1; 循次++) {

    重试 f();
    格式化 "R2 ok\n", 0;
    返 0;

    }
    返 0;
}
