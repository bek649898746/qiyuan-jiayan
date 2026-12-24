/* 锚 18 · switch 降级：fallthrough 与 break
 *
 * 形态：switch 分支串联、break、default
 * 缺陷：case 边界比较错（严格比较 vs 等于）、break 落错位置、降级成 if 链后顺序错
 */
#include <stdio.h>

static int f(int n)
{
    int r = 0;

    switch (n) {
    case 1:
        r += 1;          /* fallthrough */
    case 2:
        r += 2;
        break;
    case 3:
        r += 4;
        break;
    default:
        r = -1;
        break;
    }
    return r;
}

int main(void)
{
    printf("n1_eq3=%d\n", f(1) == 3);    /* 1 -> 1+2 */
    printf("n2_eq2=%d\n", f(2) == 2);
    printf("n3_eq4=%d\n", f(3) == 4);
    printf("n9_eqneg1=%d\n", f(9) == -1);
    printf("n0_eqneg1=%d\n", f(0) == -1);
    return 0;
}
