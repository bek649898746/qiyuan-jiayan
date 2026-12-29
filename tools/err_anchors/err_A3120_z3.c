// @EXPECTED err:A3120
/* D2 distinct trigger form (helper) for A3120 (2026-12-19) */
#包含 <stdio.h>
整 计 = 0;
空 累(空 *a) { (空)a; 计 = 计 + 1; }
函数 整 避甲(空) {
 结构化并发 失败即停 { 线程 t 跑 累, 0; } 返 计; 
}
函数 整 主(空) { 返 避甲(); }

