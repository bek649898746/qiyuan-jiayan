/* 锚 19 · goto 与标号生命周期
 *
 * 形态：向前/向后 goto、跳出循环、标号在条件跳位置之后
 * 缺陷：break/goto 目标标号被定义在错误位置（legacy 曾「标号被定义在错误位置」）
 */
#include <stdio.h>

int main(void)
{
    int i = 0;
    int s = 0;
    int j = 0;
    int found = -1;

    /* 向后 goto */
loop:
    s += i;
    i++;
    if (i < 5) goto loop;
    printf("loop_sum_eq10=%d\n", s == 10);
    printf("i_eq5=%d\n", i == 5);

    /* 跳出循环 */
    for (j = 0; j < 10; j++) {
        if (j == 3) goto out;
    }
out:
    printf("brk_j_eq3=%d\n", j == 3);

    /* 标号在条件跳之后 */
    if (s == 10) goto tail;
    found = 0;
tail:
    printf("tail_reached=%d\n", 1);
    printf("found=%d\n", found == -1);
    return 0;
}
