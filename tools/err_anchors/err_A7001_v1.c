// @EXPECTED err:A7001
// @EXPECTED compile_fail
/* D2 distinct trigger form (if1) for A7001 (2026-12-19) */
# 包含 <stdio.h>
 
 
 
构 S { 整 x; }
契约 S;
函数 整 主(空) {
若 (1) {

    契约哈希(未登记);
    返 0;

    }
    返 0;
}
