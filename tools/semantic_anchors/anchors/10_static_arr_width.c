/* 锚 10 · 静态数组元素宽（按声明处）
 *
 * 形态：static unsigned short tab[] / static char 表
 * 缺陷：元素宽按 4 或按 8 取，未按声明类型的真实宽（short=2、char=1）
 * 来源：刀2153「静态数组元素宽按声明处（yuv4mpegdec 20/16）」
 */
#include <stdio.h>

static unsigned short tab16[4] = { 0x1111u, 0x2222u, 0x3333u, 0x4444u };
static unsigned char  tab8[4]  = { 0x01u, 0x02u, 0x03u, 0x04u };

int main(void)
{
    printf("sz16_eq8=%d\n", sizeof(tab16) == 8);
    printf("sz8_eq4=%d\n", sizeof(tab8) == 4);

    printf("t0=%d\n", tab16[0] == 0x1111u);
    printf("t1=%d\n", tab16[1] == 0x2222u);
    printf("t3=%d\n", tab16[3] == 0x4444u);

    printf("c0=%d\n", tab8[0] == 0x01u);
    printf("c3=%d\n", tab8[3] == 0x04u);

    /* 取址后按下标读（静态数组基址路径） */
    {
        unsigned short *p = tab16;
        printf("p2=%d\n", p[2] == 0x3333u);
    }
    return 0;
}
