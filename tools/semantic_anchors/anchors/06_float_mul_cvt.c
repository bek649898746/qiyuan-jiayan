/* 锚 06 · 浮点乘法结果不得被后续整数转换覆盖
 *
 * 形态：int * float 的混合浮点乘法
 * 缺陷：legacy 曾发 mulsd 后又一条 cvtsi2sd 把正确结果覆盖掉
 */
#include <stdio.h>

volatile int   g_n = 3;
volatile float g_f = 1.5f;

int main(void)
{
    int n = g_n;
    float f = g_f;
    double d = (double)n * (double)f;

    printf("mul_eq45=%d\n", d > 4.49 && d < 4.51);
    printf("mul_gt4=%d\n", d > 4.0);
    printf("n_eq3=%d\n", n == 3);

    /* 反向验证：1.5 * 3 也应为 4.5 */
    printf("mul_rev=%d\n", (double)f * (double)n > 4.49 && (double)f * (double)n < 4.51);
    return 0;
}
