// @EXPECTED err:A6030
// @EXPECTED compile_fail
/* D2 distinct trigger form (for1) for A6030 (2026-12-19) */
函数 整 主(空) {
遍 (整 循次 = 0; 循次 < 1; 循次++) {

    推导 未声明目标, 项 * 2 于 项 遍 0 到 3;
    格式化 "X\n";
    返 0;

    }
    返 0;
}
