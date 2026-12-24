// @EXPECTED out:LOCALPTR 16 2 1
// @EXPECTED exit:0
#include <stdio.h>
/* 族5 #106 递归类型（链表/树）正锚: 函数内 局部 C struct 标签 前向/互递归 经 **指针** 成员
   (struct A 含 struct B *b; struct B 含 struct A *a;) 合法 — 布局(16B) 与 解引用 验证. */
函数 整 主(空) {
    struct A { int v; struct B *b; };
    struct B { int w; struct A *a; };
    struct A x; struct B y;
    x.v = 1; x.b = &y;
    y.w = 2; y.a = &x;
    格式化 "LOCALPTR %d %d %d\n", (int)sizeof(struct A), x.b->w, y.a->v;
    返 (sizeof(struct A) == 16 && x.b->w == 2 && y.a->v == 1) ? 0 : 1;
}
