// @EXPECTED err:A6069
// @EXPECTED compile_fail
/* D2 distinct trigger form (if1) for A6069 (2026-12-19) */
类型 对(T) = 构 { T 一, 二 };

函数 整 主(空) {
若 (1) {

    对(123) x;
    返 0;

    }
    返 0;
}
