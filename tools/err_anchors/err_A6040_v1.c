// @EXPECTED err:A6040
// @EXPECTED compile_fail
/* D2 distinct trigger form (if1) for A6040 (2026-12-19) */
注解 版本 = "1";
函数 整 主(空) {
若 (1) {

    字 *k = "版本";
    格式化 "N [%s]\n", 注解值(k);
    返 0;

    }
    返 0;
}
