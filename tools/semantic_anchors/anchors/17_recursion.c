/* 锚 17 · 递归与深层调用
 *
 * 形态：fib / fact / 互递归
 * 缺陷：调用深度增加后栈帧/返回值错；尾调用处理错
 */
#include <stdio.h>

static int fact(int n) { return n <= 1 ? 1 : n * fact(n - 1); }

static int fib(int n) { return n < 2 ? n : fib(n - 1) + fib(n - 2); }

static int is_even(int n);
static int is_odd(int n) { return n == 0 ? 0 : is_even(n - 1); }
static int is_even(int n) { return n == 0 ? 1 : is_odd(n - 1); }

int main(void)
{
    printf("fact5_eq120=%d\n", fact(5) == 120);
    printf("fact7_eq5040=%d\n", fact(7) == 5040);
    printf("fib10_eq55=%d\n", fib(10) == 55);
    printf("fib16_eq987=%d\n", fib(16) == 987);
    printf("even10=%d\n", is_even(10));
    printf("odd10=%d\n", is_odd(10) == 0);
    return 0;
}
