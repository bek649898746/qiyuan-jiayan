// @EXPECTED err:A6036
// @EXPECTED compile_fail
/* D2 distinct trigger form (if1) for A6036 (2026-12-19) */
函数 整 主(空) {
若 (1) {

    字 *s = "abcdef";
    字 t[8];
    切片前缀 t, s, 3;
    格式化 "M %s\n", t;
    返 0;

    }
    返 0;
}
