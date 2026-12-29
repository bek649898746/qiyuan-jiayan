// @EXPECTED err:A6111
// @EXPECTED compile_fail
/* D2 distinct trigger form (for1) for A6111 (2026-12-19) */
#define 乙维 (未定义维度宏 + 3)
整 表[乙维];
整 主(空) {
遍 (整 循次 = 0; 循次 < 1; 循次++) {

    返 (整)大小(表);

    }
    返 0;
}
