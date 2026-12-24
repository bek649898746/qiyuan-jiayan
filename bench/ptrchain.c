#include <stdio.h>
/* bench v2: recursion + pointer chain */
typedef struct node { int v; struct node *next; } node;
static int walk(node *p) {
    if (!p) return 0;
    return p->v + walk(p->next);
}
static int rec(int n) {
    if (n < 2) return n;
    return rec(n - 1) + rec(n - 2);
}
static node pool[64];
int main(void) {
    int i, k, s = 0;
    for (i = 0; i < 64; i++) { pool[i].v = i * 3 + 1; pool[i].next = (i < 63) ? &pool[i + 1] : 0; }
    for (k = 0; k < 6000; k++) {
        s = (s + walk(&pool[0]) + rec(18)) & 0xffffff;
    }
    printf("%d\n", s);
    return 0;
}
