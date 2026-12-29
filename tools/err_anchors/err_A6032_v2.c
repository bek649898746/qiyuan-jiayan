// @EXPECTED err:A6032
// @EXPECTED compile_fail
/* D2 distinct trigger form (for1) for A6032 (2026-12-19) */
函数 整 取(整 x) 对照 1 ...: 11, 其他: 0;
函数 整 主(空) {
遍 (整 循次 = 0; 循次 < 1; 循次++) {
 返 取(5); 
    }
    返 0;
}
