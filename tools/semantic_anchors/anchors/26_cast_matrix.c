/* 锚 26 · 强制类型转换矩阵
 *
 * 形态：-1 转各种宽/符号的目标类型
 * 缺陷：截断方向错（零扩展 vs 符号扩展）、宽转窄丢位、无符号解释错
 */
#include <stdio.h>

volatile int g_i = -1;

int main(void)
{
    int i = g_i;

    unsigned char      uc = (unsigned char)i;        /* 255 */
    signed char        sc = (signed char)i;          /* -1  */
    unsigned short     us = (unsigned short)i;       /* 65535 */
    short              ss = (short)i;                /* -1 */
    unsigned int       ui = (unsigned int)i;         /* 4294967295 */
    long long          ll = (long long)i;            /* -1 */
    unsigned long long ull = (unsigned long long)(unsigned int)i;  /* 零扩展 */

    printf("uc_eq255=%d\n", uc == 255);
    printf("sc_eqneg1=%d\n", sc == -1);
    printf("us_eq65535=%d\n", us == 65535);
    printf("ss_eqneg1=%d\n", ss == -1);
    printf("ui_eqmax=%d\n", ui == 4294967295u);
    printf("ll_eqneg1=%d\n", ll == -1);
    printf("ull_hibit0=%d\n", (ull >> 63) == 0);

    /* 窄->宽：有符号 short 应符号扩展 */
    {
        short s2 = -2;
        int i2 = (int)s2;
        printf("s2w_eqneg2=%d\n", i2 == -2);
    }
    /* 窄->宽：无符号 short 应零扩展 */
    {
        unsigned short u2 = 65535;
        unsigned int i3 = (unsigned int)u2;
        printf("u2w_eq65535=%d\n", i3 == 65535);
    }
    return 0;
}
