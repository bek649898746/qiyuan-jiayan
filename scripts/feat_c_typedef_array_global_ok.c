/* feat_c_typedef_array_global_ok.c — typedef 数组别名 作**文件级全局对象**时丢失数组维度 (刀2031 根治 2026-12-07)
   病灶: `typedef unsigned char A[16]; A gx;` — 全局声明 只从 `[N]` 取数组维度，
        别名携带的 数组数一 不传播 ⟹ gx 按标量登记（数组尺寸=0）⟹ `gx[5]` 报 A6110
        「标量不能下标」（ar4 族; 二级别名 `typedef A B; B gx;` 同病）。
   修法: C11 6.7.8p2 —— 别名的数组维度是类型的一部分 ⟹ 无显式 `[..]` 时从 型定表.数组数一 继承。
   本锚: 一级 + 二级别名 全局对象, 下标写读 + sizeof 双重断言。 */
// @EXPECTED out:16 5 32
// @EXPECTED exit:0
#include <stdio.h>

typedef unsigned char A[16];
typedef A B;

A g1;
B g2;

typedef B C[2];
C gc;

int main(void)
{
    g1[5] = 5;
    g2[6] = 7;
    gc[1][2] = 9;
    printf("%d %d %d\n", (int)sizeof(B), (int)g1[5], (int)sizeof(C));
    return 0;
}
