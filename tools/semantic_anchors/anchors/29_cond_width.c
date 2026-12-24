/* 锚 29 · 条件比较宽度与符号（刀2120 条件跳宽度 / 刀2129 条件宽度快照）
 *
 * 形态：int 有符号比较、负数比较、unsigned 比较
 * 缺陷：条件跳用了错误宽度或符号 ⟹ 比较结果翻；回放期用陈旧词法上下文重算宽度
 */
#include <stdio.h>

volatile int g_a = 100;
volatile int g_b = 200;
volatile int g_n1 = -5;
volatile int g_n2 = 3;
volatile unsigned int g_u1 = 5u;
volatile unsigned int g_u2 = 0xFFFFFFFFu;

int main(void)
{
    int a = g_a;
    int b = g_b;
    int n1 = g_n1;
    int n2 = g_n2;
    unsigned int u1 = g_u1;
    unsigned int u2 = g_u2;

    printf("lt=%d\n", a < b);
    printf("gt=%d\n", a > b);
    printf("le=%d\n", a <= b);
    printf("ge=%d\n", a >= b);
    printf("eq=%d\n", a == b);
    printf("ne=%d\n", a != b);

    printf("neg_lt=%d\n", n1 < n2);
    printf("neg_gt=%d\n", n1 > n2);

    printf("u_lt=%d\n", u1 < u2);
    printf("u_gt=%d\n", u1 > u2);

    /* 与 0 比较（常见空指针/计数判断形态） */
    printf("gt_zero=%d\n", a > 0);
    printf("n1_lt0=%d\n", n1 < 0);
    return 0;
}
