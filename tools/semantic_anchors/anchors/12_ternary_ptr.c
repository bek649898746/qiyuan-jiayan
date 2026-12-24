/* 锚 12 · 三目 + 结构体返回 + 指针
 *
 * 形态：P p = c ? mk(3,4) : mk(5,6);  以及三目选指针
 * 缺陷：结构体返回（sret）在三目分支里丢一环；或三目两侧类型处理不一致
 * 来源：刀2124「结构体返回 调用/三目 与 数组元素/成员链 支补 IR jmp」
 */
#include <stdio.h>

typedef struct { int x; int y; } P;

static P mk(int x, int y)
{
    P r;
    r.x = x;
    r.y = y;
    return r;
}

int main(void)
{
    volatile int c1 = 1;
    volatile int c0 = 0;
    int va = 100;
    int vb = 200;
    P p1;
    P p2;
    int *sel;

    p1 = c1 ? mk(3, 4) : mk(5, 6);
    p2 = c0 ? mk(3, 4) : mk(5, 6);

    printf("t1_x=%d\n", p1.x == 3);
    printf("t1_y=%d\n", p1.y == 4);
    printf("t0_x=%d\n", p2.x == 5);
    printf("t0_y=%d\n", p2.y == 6);

    /* 三目选指针 */
    sel = c1 ? &va : &vb;
    printf("sel_a=%d\n", *sel == 100);
    sel = c0 ? &va : &vb;
    printf("sel_b=%d\n", *sel == 200);
    return 0;
}
