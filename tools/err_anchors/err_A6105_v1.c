// @EXPECTED err:A6105
// @EXPECTED compile_fail
/* D2 distinct trigger form (if1) for A6105 (2026-12-19) */
#包含 <stdio.h>
 
 
 
函数 整 主(空) {
若 (1) {

    整 a[8];
    切片 双 s = a 从 2 到 5;
    格式化 "%d\n", (整)s.n;
    返 0;

    }
    返 0;
}
