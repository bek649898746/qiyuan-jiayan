// @EXPECTED err:A6112
/* D2 distinct trigger form (if1) for A6112 (2026-12-19) */
整 主(空) {
若 (1) {
 整 x = 1; 整 hit = 0; 若 (x > 5):
 hit = hit + 1; 输出("hit=%d\n", hit); 返 0; 
    }
    返 0;
}
