// @EXPECTED err:A6103
// @EXPECTED compile_fail
/* D2 distinct trigger form (if1) for A6103 (2026-12-19) */
#包含 <stdio.h>
 
 
 
函数 整 主(空) {
若 (1) {

    细化 双(1, 2) 甲 = 1;
    格式化 "%d\n", 甲;
    返 0;

    }
    返 0;
}
