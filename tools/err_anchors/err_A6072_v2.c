// @EXPECTED err:A6072
// @EXPECTED compile_fail
/* D2 distinct trigger form (for1) for A6072 (2026-12-19) */
函数 整 主(空) {
遍 (整 循次 = 0; 循次 < 1; 循次++) {

    常 字 *键 = "packed";
    格式化 "N [%s]\n", 属性值(键);
    返 0;

    }
    返 0;
}
