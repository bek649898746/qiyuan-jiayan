// @EXPECTED err:A6016
// @EXPECTED compile_fail
/* D2 distinct trigger form (for1) for A6016 (2026-12-19) */
整 主(空) {
遍 (整 循次 = 0; 循次 < 1; 循次++) {

    判别 色 于 { 红, 绿, 蓝 };
    构 色 c;
    c.tag = 色_红;
    整 r = 0;
    依据 r, c.tag 穷尽 色 对照 色_红: 1, 色_绿: 2;
    返 0;

    }
    返 0;
}
