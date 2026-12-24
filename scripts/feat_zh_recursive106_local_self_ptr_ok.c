// @EXPECTED out:LOCALSELF 16 2 3
// @EXPECTED exit:0
#include <stdio.h>
/* 族5 #106 递归类型（链表/树）正锚: 函数内 局部 C struct 标签 自引用 经 **指针** 成员
   (struct S 含 struct S *next;) 合法 — 链表 遍历 验证. */
函数 整 主(空) {
    struct S { int v; struct S *next; };
    struct S c; c.v = 3; c.next = 0;
    struct S b; b.v = 2; b.next = &c;
    格式化 "LOCALSELF %d %d %d\n", (int)sizeof(struct S), b.v, b.next->v;
    返 (sizeof(struct S) == 16 && b.v == 2 && b.next->v == 3) ? 0 : 1;
}
