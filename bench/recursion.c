/* N5 ext bench: recursion — 非尾递归 fib（调用开销 / 无内联覆盖） */
#include <stdio.h>

static long long fib(int n) {
    if (n < 2) return (long long)n;
    return fib(n - 1) + fib(n - 2);
}

int main(void) {
    printf("RECURSION %lld\n", fib(33));
    return 0;
}
