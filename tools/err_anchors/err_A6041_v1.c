// @EXPECTED err:A6041
// @EXPECTED compile_fail
/* D2 distinct trigger form (if1) for A6041 (2026-12-19) */
注解 版本 = "1";
函数 整 主(空) {
若 (1) {

    格式化 "N [%s]\n", 注解值("不存在");
    返 0;

    }
    返 0;
}
