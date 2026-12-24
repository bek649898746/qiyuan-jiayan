/* 锚 13 · 位域读写与截断
 *
 * 形态：struct { unsigned a:3; unsigned b:5; unsigned c:8; };
 * 缺陷：位域偏移/掩码算错；超出位宽的赋值不截断
 */
#include <stdio.h>

struct BF { unsigned a:3; unsigned b:5; unsigned c:8; };

int main(void)
{
    struct BF x;

    x.a = 5u;
    x.b = 17u;
    x.c = 200u;

    printf("a_eq5=%d\n", x.a == 5u);
    printf("b_eq17=%d\n", x.b == 17u);
    printf("c_eq200=%d\n", x.c == 200u);

    /* 3 位位域最大 7：赋 11 应截断为 3 */
    x.a = 11u;
    printf("a_trunc_eq3=%d\n", x.a == 3u);

    /* 改一个字段不得影响邻居 */
    x.b = 1u;
    printf("c_kept=%d\n", x.c == 200u);
    printf("a_kept=%d\n", x.a == 3u);
    return 0;
}
