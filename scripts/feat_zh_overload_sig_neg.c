// @EXPECTED compile_fail
// @EXPECTED err:A9007
/* 族13 #257 负锚: 重载 * 到 形参个数不符 的 函数 必须 响亮拒绝 (原静默接受, 运行得垃圾). */
typedef struct { int v; } 智能;
static int 智错(智能 s, 智能 t, 智能 u) { 返 s.v; }
函数 整 主(空) {
    重载 * 智能 = 智错;
    智能 a; a.v = 42;
    整 x = *a;
    格式化 "%d\n", x;
    返 0;
}
