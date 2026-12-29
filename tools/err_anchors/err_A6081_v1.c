// @EXPECTED err:A6081
// @EXPECTED compile_fail
/* D2 distinct trigger form (if1) for A6081 (2026-12-19) */
#包含 <stdio.h>
 
静 空 thread_create(整 *t, 空 (*fn)(整), 整 arg) { (空)t; fn(arg); }
静 空 thread_join(整 *t) { (空)t; }
函数 整 主(空) {
若 (1) {

    线程 t1 跑 123, 1;
    等待 t1;
    返 0;

    }
    返 0;
}
