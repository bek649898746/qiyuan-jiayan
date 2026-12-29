// @EXPECTED err:A6072
// @EXPECTED compile_fail
/* D2 distinct trigger form (if1) for A6072 (2026-12-19) */
函数 整 主(空) {
若 (1) {

    常 字 *键 = "packed";
    格式化 "N [%s]\n", 属性值(键);
    返 0;

    }
    返 0;
}
