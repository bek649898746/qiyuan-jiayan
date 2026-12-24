/* 锚 36 · 局部变量取址的帧偏移（刀2151 tee.c / http.c）
 *
 * 形态：&a / &b / &c 传参；多次对不同局部取址
 * 缺陷：取址偏移按「发射时刻的帧大小」快照算，帧后续增长后偏移失配 ⟹ 读到别的局部
 */
#include <stdio.h>

static int take(int *p) { return *p; }

int main(void)
{
    int a = 11;
    int b = 22;
    int c = 33;
    int d = 44;
    int *pa = &a;
    int *pc = &c;
    int ok;

    printf("take_a=%d\n", take(&a) == 11);
    printf("take_b=%d\n", take(&b) == 22);
    printf("take_c=%d\n", take(&c) == 33);
    printf("take_d=%d\n", take(&d) == 44);

    printf("pa=%d\n", *pa == 11);
    printf("pc=%d\n", *pc == 33);

    ok = ((take(&a) == 11) + (take(&c) == 33)) == 2;
    printf("both=%d\n", ok);
    return 0;
}
