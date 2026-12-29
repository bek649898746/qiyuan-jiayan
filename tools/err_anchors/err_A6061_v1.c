// @EXPECTED err:A6061
// @EXPECTED compile_fail
/* D2 distinct trigger form (if1) for A6061 (2026-12-19) */
#包含 <stdio.h>
 
字 *键 = "abc";
函数 整 主(空) {
若 (1) {

    整 甲 = 编译期 哈希(键);
    格式化 "NEVER %%d\n", 甲;
    返 0;

    }
    返 0;
}
