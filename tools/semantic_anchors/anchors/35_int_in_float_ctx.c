/* 锚 35 · 浮点上下文里的整数成员读取（刀2155 transform.c）
 *
 * 形态：(double)s.num / (double)s.den —— 整数成员在双精度表达式中被读
 * 缺陷：整数成员按错误宽度读、或未转为浮点就参与运算
 */
#include <stdio.h>

typedef struct { int num; int den; } F;

static F fs[2] = { { 3, 2 }, { 5, 4 } };

int main(void)
{
    int j = 1;
    double v1;
    double v0;

    printf("num_eq5=%d\n", fs[1].num == 5);
    printf("den_eq4=%d\n", fs[1].den == 4);

    v1 = (double)fs[j].num / (double)fs[j].den;   /* 5/4 = 1.25 */
    printf("v1_eq125=%d\n", v1 > 1.24 && v1 < 1.26);

    v0 = (double)fs[0].num / (double)fs[0].den;   /* 3/2 = 1.5 */
    printf("v0_eq15=%d\n", v0 > 1.49 && v0 < 1.51);

    /* 整数乘法后转浮点 */
    printf("mul_eq15=%d\n", (double)(fs[0].num * fs[1].den) > 11.9 &&
                            (double)(fs[0].num * fs[1].den) < 12.1);
    return 0;
}
