/* 锚 20 · 指针算术与差值
 *
 * 形态：p+3 / q-p / *(q-2) / 指针自增
 * 缺陷：元素宽缩放错（按 1 或按 8）⟹ 指针运算落到错误地址
 */
#include <stdio.h>

static int a[8] = { 0, 1, 2, 3, 4, 5, 6, 7 };

int main(void)
{
    int *p = a;
    int *q = a + 3;

    printf("diff_eq3=%d\n", (q - p) == 3);
    printf("p3_eq3=%d\n", *(p + 3) == 3);
    printf("qm2_eq1=%d\n", *(q - 2) == 1);
    printf("idx5_eq5=%d\n", p[5] == 5);

    /* 自增后取值 */
    p++;
    printf("after_inc_eq1=%d\n", *p == 1);
    p += 2;
    printf("after_add2_eq3=%d\n", *p == 3);

    printf("cmp_gt=%d\n", q > p);
    return 0;
}
