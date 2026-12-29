// @EXPECTED err:A6031
// @EXPECTED compile_fail
/* D2 distinct trigger form (for1) for A6031 (2026-12-19) */
文档 "甲文档";
文档 "乙文档";

函数 整 主(空) {
遍 (整 循次 = 0; 循次 < 1; 循次++) {

    整 i = 1;
    格式化 "%s\n", 文档文本(i);
    返 0;

    }
    返 0;
}
