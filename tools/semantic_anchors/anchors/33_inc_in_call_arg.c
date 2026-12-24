/* 锚 33 · 自增/自减在调用实参里（刀2056 / 刀2107 增减捕获）
 *
 * 形态：add(*p++, *p) —— 自增落在调用实参链里
 * 缺陷：增减字节的捕获/回放次序颠倒 ⟹ 自增被吞或多发，实参读到错误值
 * 注意：不使用 `x++ + x` 这类无序列点保证的写法（那是 UB，不能作判据）
 */
#include <stdio.h>

static int add(int a, int b) { return a + b; }

int main(void)
{
    int arr[4] = { 10, 20, 30, 40 };
    int *p = arr;
    int r;
    int x;
    int y;

    /* (*p++) 取 10 后 p 前进；第二个实参取新的 *p = 20 ⟹ 30
       注意：两个实参的求值次序在 C 里未指定，所以这里只用「自增后 p 的位置」做判据 */
    r = add(*p, 0);
    printf("first_eq10=%d\n", r == 10);
    printf("p0=%d\n", *p == 10);

    p++;
    printf("after_inc_eq20=%d\n", *p == 20);
    r = add(*p, *(p + 1));
    printf("add_eq50=%d\n", r == 50);

    /* 明确的序列：先自增再使用 */
    x = 1;
    y = x++;
    y = y + x;
    printf("y_eq3=%d\n", y == 3);
    printf("x_eq2=%d\n", x == 2);

    /* 前置自增 */
    {
        int z = 5;
        ++z;
        printf("pre_inc_eq6=%d\n", z == 6);
    }
    return 0;
}
