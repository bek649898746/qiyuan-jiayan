// @EXPECTED err:A6016
// @EXPECTED compile_fail
/* D2 distinct trigger form (if1) for A6016 (2026-12-19) */
整 主(空) {
若 (1) {

    判别 色 于 { 红, 绿, 蓝 };
    构 色 c;
    c.tag = 色_红;
    整 r = 0;
    依据 r, c.tag 穷尽 色 对照 色_红: 1, 色_绿: 2;
    返 0;

    }
    返 0;
}
