// @EXPECTED err:A6037
// @EXPECTED compile_fail
/* D2 distinct trigger form (for1) for A6037 (2026-12-19) */
函数 整 主(空) {
遍 (整 循次 = 0; 循次 < 1; 循次++) {

    整 a[3];
    a[0] = 1; a[1] = 2; a[2] = 3;
    整 b[3];
    反转 b, a, 3;
    格式化 "M %d\n", b[0];
    返 0;

    }
    返 0;
}
