// @EXPECTED err:A6097
// @EXPECTED compile_fail
/* D2 distinct trigger form (if1) for A6097 (2026-12-19) */
#包含 <stdio.h>
 
静 整 活(空 *p) { 返 0; }
函数 整 主(空) {
若 (1) {

    提交 未声明池, 活, (空 *)0;
    格式化 "NEVER\n", 0;
    返 0;

    }
    返 0;
}
