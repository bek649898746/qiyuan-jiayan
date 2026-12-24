/* 锚 09 · 结构体数组元素步长
 *
 * 形态：S arr[N]; S *p = arr;  p[i] / p[i++]
 * 缺陷：元素步长被钳成 4（或按 8），未按真实 sizeof(S)
 * 来源：刀2117「存态32 结构体元素步长不再钳成 4 —— p[i++] 16B 结构体按真实 sizeof 缩放」
 */
#include <stdio.h>

typedef struct { int a; int b; int c; int d; } S16;   /* 16 字节 */

int main(void)
{
    S16 arr[3];
    S16 *p = arr;
    int k = 0;

    arr[0].a = 11; arr[0].b = 12; arr[0].c = 13; arr[0].d = 14;
    arr[1].a = 21; arr[1].b = 22; arr[1].c = 23; arr[1].d = 24;
    arr[2].a = 31; arr[2].b = 32; arr[2].c = 33; arr[2].d = 34;

    printf("sizeof_eq16=%d\n", sizeof(S16) == 16);
    printf("a0=%d\n", arr[0].a == 11);
    printf("b1=%d\n", arr[1].b == 22);
    printf("d2=%d\n", arr[2].d == 34);

    /* 指针下标 */
    printf("p0=%d\n", p[0].a == 11);
    printf("p1=%d\n", p[1].a == 21);
    printf("p2=%d\n", p[2].a == 31);

    /* p[i++] 形态（本锚的主要目标） */
    printf("pk0=%d\n", p[k++].a == 11);
    printf("pk1=%d\n", p[k++].a == 21);
    printf("k_eq2=%d\n", k == 2);
    return 0;
}
