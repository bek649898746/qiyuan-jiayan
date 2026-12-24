/* 锚 03 · unsigned int 的比较与右移
 *
 * 形态：unsigned int 与 INT_MAX 之上的值做比较 / 右移
 * 缺陷：若把 unsigned 当 signed ⟹ 比较反了、右移变算术右移（补 1）
 * 已知：qcc 这几项曾全对（不是缺陷），本锚用于防回归
 */
#include <stdio.h>

volatile unsigned int g_a = 4000000000u;   /* 0xEE6B2800 > INT_MAX */
volatile unsigned int g_b = 100u;

int main(void)
{
    unsigned int a = g_a;
    unsigned int b = g_b;

    printf("cmp_gt=%d\n", a > b);              /* 1 */
    printf("cmp_lt=%d\n", a < b);              /* 0 */
    printf("shr1_eq=%d\n", (a >> 1) == 2000000000u);
    printf("shr31_eq1=%d\n", (a >> 31) == 1u); /* 最高位为 1，逻辑右移 */
    return 0;
}
