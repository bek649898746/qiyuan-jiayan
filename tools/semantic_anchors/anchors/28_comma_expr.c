/* 锚 28 · 逗号表达式与编组次序（刀2123 态8 逗号 RHS 编组次序）
 *
 * 形态：(a, b) / r = (c = 5, c + 3) / for(i=0, j=10; ...; i++, j--)
 * 缺陷：逗号左→右的求值次序错（可能先算右边或漏掉左边）
 */
#include <stdio.h>

int main(void)
{
    int a = 0;
    int b = 0;
    int c = 0;
    int r;

    a = 1, b = 2;
    printf("ab=%d\n", ((a == 1) + (b == 2)) == 2);

    r = (c = 5, c + 3);
    printf("r_eq8=%d\n", r == 8);
    printf("c_eq5=%d\n", c == 5);

    /* for 里的逗号：i+j 恒为 10，跑 3 轮 ⟹ 30 */
    {
        int i;
        int j;
        int s = 0;
        for (i = 0, j = 10; i < 3; i++, j--) s += i + j;
        printf("for_sum_eq30=%d\n", s == 30);
        printf("i_eq3=%d\n", i == 3);
        printf("j_eq7=%d\n", j == 7);
    }
    return 0;
}
