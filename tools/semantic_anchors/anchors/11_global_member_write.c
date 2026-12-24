/* 锚 11 · 全局结构体成员写（地址口径 vs 值口径）
 *
 * 形态：static struct G gg;  gg.a = 5;  以及经指针 gp->a = 9;
 * 缺陷：全局/静态基的成员写取了「值」而不是「地址」⟹ 写到错误位置或整块写坏
 * 来源：line-log.c &global（§九十七）、bloom.c 静态槽 lea-vs-mov（§三十三）
 */
#include <stdio.h>

struct G { int a; int b; int c; };

static struct G gg;
static struct G *gp = &gg;

int main(void)
{
    gg.a = 5;
    gg.b = 7;
    gg.c = 9;

    printf("ga=%d\n", gg.a == 5);
    printf("gb=%d\n", gg.b == 7);
    printf("gc=%d\n", gg.c == 9);

    /* 经全局指针写 */
    gp->a = 50;
    gp->b = 70;
    printf("p_a=%d\n", gg.a == 50);
    printf("p_b=%d\n", gg.b == 70);
    printf("p_c_kept=%d\n", gg.c == 9);   /* 未被连带写坏 */

    /* 静态数组元素写 */
    {
        static int arr[3];
        int i = 1;
        arr[i] = 33;
        printf("arr1=%d\n", arr[1] == 33);
        printf("arr0=%d\n", arr[0] == 0);
    }
    return 0;
}
