#include <stdio.h>
/* bench v2: call/return + indirect call through function pointer table */
typedef int (*fn_t)(int);
static int op0(int x) { return x + 3; }
static int op1(int x) { return x * 5 + 1; }
static int op2(int x) { return (x ^ 17) - 2; }
static int op3(int x) { return x - 7; }
static fn_t table[4] = { op0, op1, op2, op3 };
static int direct(int x) { return (x & 255) + 11; }
int main(void) {
    int i;
    int s = 1;
    for (i = 0; i < 20000000; i++) {
        int t = table[i & 3](s);
        s = (t + direct(i)) & 0x7fffffff;
        s = (s ^ (s >> 3)) & 0x7fffffff;
    }
    printf("%d\n", s);
    return 0;
}
