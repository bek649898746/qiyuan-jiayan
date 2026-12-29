// @EXPECTED err:A9008
// @EXPECTED compile_fail
/* D2 distinct trigger form (for1) for A9008 (2026-12-19) */
构 半器 { 整 位; 整 末; }

整 半完(构 半器 *p) { 返 p->位 < p->末; }

接口 迭代器 { 有无 = 半完 }
实现 迭代器 于 半器 { 有无 = 半完 }

函数 整 主(空) {
遍 (整 循次 = 0; 循次 < 1; 循次++) {

    构 半器 h; h.位 = 0; h.末 = 3;
    整 s = 0;
    遍 x 于 h { s = s + x; }
    格式化 "%d\n", s;
    返 0;

    }
    返 0;
}
