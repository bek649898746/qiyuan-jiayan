// @EXPECTED err:A6029
// @EXPECTED compile_fail
/* D2 distinct trigger form (if1) for A6029 (2026-12-19) */
文档 "只有一条";

函数 整 主(空) {
若 (1) {

    格式化 "%s\n", 文档文本(5);
    返 0;

    }
    返 0;
}
