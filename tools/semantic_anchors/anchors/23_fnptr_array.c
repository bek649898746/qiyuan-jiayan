/* 锚 23 · 函数指针数组与回调
 *
 * 形态：OP ops[3];  ops[i](a,b)   以及把函数指针作实参
 * 缺陷：函数指针表索引缩放错；间接调用参数传递错（与锚 02 同族但不同形态）
 */
#include <stdio.h>

static int op_add(int a, int b) { return a + b; }
static int op_sub(int a, int b) { return a - b; }
static int op_mul(int a, int b) { return a * b; }

typedef int (*OP)(int, int);

static int apply(OP f, int a, int b) { return f(a, b); }

int main(void)
{
    OP ops[3];
    int i;
    int r = 0;

    ops[0] = op_add;
    ops[1] = op_sub;
    ops[2] = op_mul;

    printf("add_eq10=%d\n", ops[0](7, 3) == 10);
    printf("sub_eq4=%d\n", ops[1](7, 3) == 4);
    printf("mul_eq21=%d\n", ops[2](7, 3) == 21);

    /* 遍历：2+2=4, 2-2=0, 2*2=4 ⟹ 8 */
    for (i = 0; i < 3; i++) r += ops[i](2, 2);
    printf("loop_eq8=%d\n", r == 8);

    /* 函数指针作实参 */
    printf("apply_eq10=%d\n", apply(op_add, 7, 3) == 10);
    return 0;
}
