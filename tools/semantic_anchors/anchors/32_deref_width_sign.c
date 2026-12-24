/* 锚 32 · 窄类型结构体成员的载宽与符号性（刀2145）
 *
 * 形态：struct { short / unsigned short / unsigned char } 成员读
 * 缺陷：2 字节成员按 4 字节载、或 unsigned short 丢符号性（65530 被当 -6）
 * 说明：本锚**不测裸 char**（裸 char 符号性是独立锚 41 的范围）
 */
#include <stdio.h>

typedef struct {
    short          s;
    unsigned short us;
    unsigned char  uc;
} T;

int main(void)
{
    T t;
    short as[2];
    int sum;

    t.s  = -3;
    t.us = 65530u;
    t.uc = 250u;

    printf("s_neg3=%d\n", t.s == -3);
    printf("us_65530=%d\n", t.us == 65530u);
    printf("us_gt32k=%d\n", t.us > 32767u);
    printf("uc_250=%d\n", t.uc == 250u);
    printf("uc_gt127=%d\n", t.uc > 127u);

    /* 写 us 不得破坏 uc */
    printf("uc_kept=%d\n", t.uc == 250u);

    /* 窄数组求和：-3 + 10 = 7 */
    as[0] = -3;
    as[1] = 10;
    sum = as[0] + as[1];
    printf("sum_eq7=%d\n", sum == 7);

    /* signed short 参与运算必须符号扩展到 int */
    printf("widen_neg=%d\n", (int)t.s == -3);
    return 0;
}
