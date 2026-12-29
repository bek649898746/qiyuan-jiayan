// @EXPECTED err:A6036
// @EXPECTED compile_fail
/* D2 distinct trigger form (for1) for A6036 (2026-12-19) */
函数 整 主(空) {
遍 (整 循次 = 0; 循次 < 1; 循次++) {

    字 *s = "abcdef";
    字 t[8];
    切片前缀 t, s, 3;
    格式化 "M %s\n", t;
    返 0;

    }
    返 0;
}
