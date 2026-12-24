/* 锚 38 · float / double 混合运算
 *
 * 形态：float 与 double 相加/相乘、float 提升到 double
 * 缺陷：单精度被当双精度处理（或反之）⟹ 精度与结果都错
 * 来源：异常 1「float* 的指向元素按 8 字节处理」同族
 */
#include <stdio.h>

volatile float  g_f = 1.5f;
volatile double g_d = 2.25;

int main(void)
{
    float f = g_f;
    double d = g_d;
    double s = (double)f + d;            /* 3.75 */
    float  t = f * (float)d;             /* 3.375 */
    double u;

    printf("sum_eq375=%d\n", s > 3.74 && s < 3.76);
    printf("mul_eq3375=%d\n", t > 3.37 && t < 3.38);
    printf("f_eq15=%d\n", f > 1.49 && f < 1.51);
    printf("d_eq225=%d\n", d > 2.24 && d < 2.26);

    /* float 提升到 double 后相乘 */
    u = (double)f * (double)f;           /* 2.25 */
    printf("sq_eq225=%d\n", u > 2.24 && u < 2.26);

    /* 整数与 float 混合 */
    printf("int_float=%d\n", (3 * f) > 4.49 && (3 * f) < 4.51);
    return 0;
}
