// @EXPECTED compile_fail
// @EXPECTED err:A6117
#include <stdio.h>
/* 族5 #106 递归类型（链表/树）负锚: C `struct` 标签 互递归 值成员 (struct A 含 struct B b; struct B 含 struct A a;) → 无限大小.
   修复前: 未知标签 值字段 被当 4B 标量字段 静默编译 rc=0 (A=8 B=12); 修复后 待值型候选 + 定义完成回填环检 → A6117. */
struct A { int v; struct B b; };
struct B { int w; struct A a; };
int main(void) { return 0; }
