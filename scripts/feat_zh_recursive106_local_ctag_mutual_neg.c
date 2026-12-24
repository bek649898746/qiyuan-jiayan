// @EXPECTED compile_fail
// @EXPECTED err:A6117
#include <stdio.h>
/* 族5 #106 递归类型（链表/树）负锚: 函数内 C struct 标签 互递归 值成员 (struct A 含 struct B b; struct B 含 struct A a;) → A6117. */
函数 整 主(空) {
    struct A { int v; struct B b; };
    struct B { int w; struct A a; };
    返 0;
}
