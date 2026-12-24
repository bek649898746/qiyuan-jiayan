/* 锚 34 · 浮点转整数的截断与扩展顺序（刀2146 hlsproto 真错码）
 *
 * 形态：(long long)(double) / (int)(double)
 * 缺陷：源扩展 32 位的顺序排在 cvttsd2si 之后 ⟹ 截断结果错
 */
#include <stdio.h>

volatile double    g_d  = 3.7;
volatile double    g_nd = -3.7;
volatile long long g_ll = 100;

int main(void)
{
    double d = g_d;
    double nd = g_nd;
    long long ll = g_ll;

    printf("trunc_eq3=%d\n", (long long)d == 3);
    printf("neg_trunc_eqneg3=%d\n", (long long)nd == -3);
    printf("roundtrip_eq100=%d\n", (long long)(double)ll == 100);
    printf("to_int_eq3=%d\n", (int)d == 3);

    /* 大于 INT_MAX 的 double 转 long long */
    printf("big_eq=%d\n", (long long)3000000000.5 == 3000000000LL);
    return 0;
}
