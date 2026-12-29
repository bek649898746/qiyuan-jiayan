// @EXPECTED err:A6023
// @EXPECTED compile_fail
/* D2 distinct trigger form (for1) for A6023 (2026-12-19) */
# 包含 <stdio.h>
 
 
 
构 盒 { 整 x; }
线程不安全 盒;

函数 整 主(空) {
遍 (整 循次 = 0; 循次 < 1; 循次++) {

    传线程 盒;
    格式化 "不可达\n", 0;
    返 0;

    }
    返 0;
}
