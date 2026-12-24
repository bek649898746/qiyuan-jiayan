/* 锚 22 · 多级指针与成员解引用层数（(*p)->x）
 *
 * 形态：T **pp;  (**pp).v / (*pp)->v
 * 缺陷：少解一层（读到地址而非值）；`**b` 续声明符漏记指深 ⟹ 免解被误置
 * 来源：刀2118「多星续声明符记真实层级 —— 原 **b 只记 数组元素尺寸=8、漏 指深」
 */
#include <stdio.h>

struct S { int v; int w; };

int main(void)
{
    struct S s1;
    struct S *p1;
    struct S **pp;
    struct S ***ppp;
    int x = 7;
    int *ip = &x;
    int **ipp = &ip;

    s1.v = 42;
    s1.w = 43;
    p1 = &s1;
    pp = &p1;
    ppp = &pp;

    printf("one_dot=%d\n", (*p1).v == 42);
    printf("one_arrow=%d\n", p1->v == 42);
    printf("two_dot=%d\n", (**pp).v == 42);
    printf("two_arrow=%d\n", (*pp)->v == 42);     /* 本锚主要目标 */
    printf("two_arrow_w=%d\n", (*pp)->w == 43);
    printf("three=%d\n", (**ppp)->v == 42);

    /* int 多级 */
    printf("int_two=%d\n", **ipp == 7);
    printf("int_two2=%d\n", *(*ipp) == 7);
    return 0;
}
