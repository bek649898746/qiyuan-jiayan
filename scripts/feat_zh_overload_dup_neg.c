// @EXPECTED compile_fail
// @EXPECTED err:A9001
/* 族13 #255-#261 负锚: 同一 (运算符, 类型) 重复注册必须 响亮拒绝 (原静默后者覆盖). */
typedef struct { int v; } 智能;
static 智能 智取(智能 s, 智能 t) { 智能 r; r.v = s.v + t.v; 返 r; }
static 智能 智改(智能 s, 智能 t) { 智能 r; r.v = s.v * t.v; 返 r; }
函数 整 主(空) {
    重载 + 智能 = 智取;
    重载 + 智能 = 智改;
    智能 a; a.v = 1; 智能 b; b.v = 2;
    智能 c = a + b;
    格式化 "%d\n", c.v;
    返 0;
}
