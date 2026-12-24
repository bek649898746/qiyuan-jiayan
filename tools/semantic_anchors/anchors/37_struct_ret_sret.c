/* 锚 37 · 结构体返回（sret 隐藏指针）
 *
 * 形态：T3 mk(int x) 返回值；T3 t = mk(5)；丢弃返回值
 * 缺陷：sret 隐藏指针实参未传 / 返回后临时物化错 / 丢弃返回值的调用漏一整段
 * 来源：刀2133 丢弃返回值的 sret 调用纳入整段捕获、刀2154 64 位实参符号扩展
 */
#include <stdio.h>

typedef struct { int a; int b; int c; } T3;

static T3 mk(int x)
{
    T3 r;
    r.a = x;
    r.b = x + 1;
    r.c = x + 2;
    return r;
}

static int use_dropped(void)
{
    mk(100);          /* 丢弃返回值 */
    return 7;
}

static int use_nested(void)
{
    T3 t = mk(10);
    return t.a + t.b + t.c;    /* 10+11+12 = 33 */
}

int main(void)
{
    T3 t = mk(5);

    printf("a_eq5=%d\n", t.a == 5);
    printf("b_eq6=%d\n", t.b == 6);
    printf("c_eq7=%d\n", t.c == 7);
    printf("nested_eq33=%d\n", use_nested() == 33);
    printf("dropped_eq7=%d\n", use_dropped() == 7);

    /* 结构体返回后立即取成员 */
    printf("direct_eq5=%d\n", mk(5).a == 5);
    return 0;
}
