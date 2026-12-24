/* 锚 40 · 复合字面量 / static inline 返回
 *
 * 形态：static inline T3 mk() 返回结构体；复合字面量式构造
 * 缺陷：宿主是 static inline 的返回（§三十六：openssl/time.c -27 就卡在这里）
 *       或复合字面量构造的结构体字段错
 */
#include <stdio.h>

typedef struct { int a; int b; } P;
typedef struct { int x; long long y; } Q;   /* 混合宽度成员 */

static inline P mkp(int x, int y)
{
    P r;
    r.a = x;
    r.b = y;
    return r;
}

static inline Q mkq(int x, long long y)
{
    Q r;
    r.x = x;
    r.y = y;
    return r;
}

int main(void)
{
    P p = mkp(3, 4);
    Q q = mkq(9, 1234567890123LL);

    printf("p_a_eq3=%d\n", p.a == 3);
    printf("p_b_eq4=%d\n", p.b == 4);
    printf("p_sum_eq7=%d\n", (p.a + p.b) == 7);

    printf("q_x_eq9=%d\n", q.x == 9);
    printf("q_y_eq=%d\n", q.y == 1234567890123LL);
    printf("q_y_hibit0=%d\n", (q.y >> 63) == 0);
    return 0;
}
