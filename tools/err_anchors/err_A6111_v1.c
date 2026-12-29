// @EXPECTED err:A6111
// @EXPECTED compile_fail
/* D2 distinct trigger form (if1) for A6111 (2026-12-19) */
#define 乙维 (未定义维度宏 + 3)
整 表[乙维];
整 主(空) {
若 (1) {

    返 (整)大小(表);

    }
    返 0;
}
