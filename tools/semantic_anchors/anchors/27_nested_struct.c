/* 锚 27 · 结构体嵌套与整块拷贝
 *
 * 形态：三层嵌套 o.mid.in.a；结构体相互赋值 o.mid.in = x
 * 缺陷：嵌套成员偏移累加错；整块结构体赋值只拷了一部分字节
 */
#include <stdio.h>

struct In  { int a; int b; };
struct Mid { struct In in; int c; };
struct Out { struct Mid mid; int d; };

int main(void)
{
    struct Out o;
    struct In x;

    o.mid.in.a = 1;
    o.mid.in.b = 2;
    o.mid.c = 3;
    o.d = 4;

    printf("a_eq1=%d\n", o.mid.in.a == 1);
    printf("b_eq2=%d\n", o.mid.in.b == 2);
    printf("c_eq3=%d\n", o.mid.c == 3);
    printf("d_eq4=%d\n", o.d == 4);

    /* 结构体整体赋值 */
    x.a = 7;
    x.b = 8;
    o.mid.in = x;
    printf("copy_a_eq7=%d\n", o.mid.in.a == 7);
    printf("copy_b_eq8=%d\n", o.mid.in.b == 8);
    printf("c_kept_eq3=%d\n", o.mid.c == 3);
    return 0;
}
