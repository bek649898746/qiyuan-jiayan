/* 锚 02 · 函数指针调用 + long long 负立即数实参
 *
 * 形态：typedef long long (*F2)(long long, long long);  F2 f = mn;  f(-4, 1)
 * 缺陷：函数指针调用路径下 long long 实参（负数）高位被清零
 *        ⟹ f(-4,1) 得 1（gcc: -4），而直接调用 mn(-4,1) 正确
 * 性质：静默错值 —— rc=0、不崩、结果错
 */
#include <stdio.h>

typedef long long (*F2)(long long, long long);

static long long mn(long long a, long long b) { return a < b ? a : b; }

int main(void)
{
    F2 f = mn;

    printf("via_ptr_neg=%d\n", f(-4, 1) == -4);
    printf("via_ptr_pos=%d\n", f(4, 1) == 1);
    printf("direct_neg=%d\n", mn(-4, 1) == -4);
    printf("direct_pos=%d\n", mn(4, 1) == 1);
    return 0;
}
