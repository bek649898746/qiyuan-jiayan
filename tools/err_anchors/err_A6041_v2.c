// @EXPECTED err:A6041
// @EXPECTED compile_fail
/* D2 distinct trigger form (for1) for A6041 (2026-12-19) */
注解 版本 = "1";
函数 整 主(空) {
遍 (整 循次 = 0; 循次 < 1; 循次++) {

    格式化 "N [%s]\n", 注解值("不存在");
    返 0;

    }
    返 0;
}
