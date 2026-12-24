/* 锚 05 · float* 元素步长与读宽
 *
 * 形态：float 数组 + float* 指针遍历
 * 缺陷：float* 的指向元素按 8 字节处理 ⟹ 步长错、读到错误值（legacy 曾发 mov rax,[rax] 8B 读）
 */
#include <stdio.h>

static float  fd[4] = { 1.5f, 2.5f, 3.5f, 4.5f };
static float *p = fd;

int main(void)
{
    double s = 0.0;
    int i;

    for (i = 0; i < 4; i++) s = s + (double)p[i];

    printf("sum_eq12=%d\n", s > 11.99 && s < 12.01);
    printf("p0_eq15=%d\n", (double)p[0] > 1.49 && (double)p[0] < 1.51);
    printf("p1_eq25=%d\n", (double)p[1] > 2.49 && (double)p[1] < 2.51);
    printf("p3_eq45=%d\n", (double)p[3] > 4.49 && (double)p[3] < 4.51);
    return 0;
}
