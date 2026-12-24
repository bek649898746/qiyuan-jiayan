/* 44: 8-byte struct pass-by-value (<=8B struct in one 8-byte slot).
   Bug: argument movsxd truncated high 32 bits -> second member lost in callee. */
#include <stdio.h>
struct P { int x; int y; };
int sum(struct P p) {
    return p.x + p.y;
}
int main(void) {
    struct P a = {10, 20};
    struct P b = (struct P){11, 22};
    printf("%d %d\n", a.x, a.y);
    printf("%d %d\n", b.x, b.y);
    printf("%d %d\n", sum(a), sum(b));
    printf("%d\n", sum((struct P){7, 8}));
    return 0;
}
