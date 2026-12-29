// @EXPECTED err:A6090
// @EXPECTED compile_fail
/* D2 distinct trigger form (if1) for A6090 (2026-12-19) */
#包含 <stdio.h>
 
函数 整 主(空) {
若 (1) {

    数据流 整 甲 = 1;
    甲 += 5;
    格式化 "NEVER %d\n", 甲;
    返 0;

    }
    返 0;
}
