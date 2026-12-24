/* 锚 04 · 32→64 位扩展方向（零扩展 vs 符号扩展）
 *
 * 形态：(unsigned long long)unsigned_int 应零扩展；(unsigned long long)signed_int 应符号扩展
 *       包括「作为实参传递」这条路径（对应 IR压实参 的 64 位转型特判）
 * 缺陷：无条件补 movsxd（符号扩展）⟹ (unsigned long long)2147483648u 变成负数扩展
 * 注意：避开大立即数 ull 字面量，改用 >>63 判最高位
 */
#include <stdio.h>

volatile unsigned int g_e = 2147483648u;   /* 2^31 */
volatile int g_n = -1;

static int hi_bit_u(unsigned long long x) { return (x >> 63) == 1; }

int main(void)
{
    unsigned int e = g_e;
    int n = g_n;

    /* unsigned 零扩展 ⟹ (ull)e 的高位为 0 */
    printf("cast_u_hibit=%d\n", hi_bit_u((unsigned long long)e));   /* 0 */
    printf("cast_u_eq=%d\n", (unsigned long long)e == 2147483648ull);

    /* signed 符号扩展 ⟹ (ull)n 的高位为 1 */
    printf("cast_n_hibit=%d\n", hi_bit_u((unsigned long long)n));   /* 1 */

    /* 实参路径 */
    printf("arg_u_hibit=%d\n", hi_bit_u((unsigned long long)(e + 0)));
    return 0;
}
