// @EXPECTED err:A3107
/* D2 distinct trigger form (if1) for A3107 (2026-12-19) */
# 包含 <stdio.h>
 
构 Y { 整 *p; }
函数 整 主(空) {
若 (1) {

    构 Y 项[3]; 整 v0=1,v1=2; 项[0].p=&v0; 项[1].p=&v1;
    整 i = 1;
    整 *got;
    移入 got, 项[i].p;            
    若 (got != &v1) { 格式化 "FAIL\n"; 返 1; }
    返 0;

    }
    返 0;
}
