// @EXPECTED err:A6112
/* D2 distinct trigger form (for1) for A6112 (2026-12-19) */
整 主(空) {
遍 (整 循次 = 0; 循次 < 1; 循次++) {
 整 x = 10; 整 hit = 0; 若 (x > 5) { hit = hit + 1; }
 否:
 hit = hit + 100; 输出("hit=%d\n", hit); 返 0; 
    }
    返 0;
}
