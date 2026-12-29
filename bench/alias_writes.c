/* N5 ext bench: alias_writes — 指针别名写后读（alias write；任何 load CSE 必须保守） */
#include <stdio.h>

int main(void) {
    int a[64];
    int *p = a;
    int *q = a + 1;
    long long s = 0;
    int i, r;
    for (i = 0; i < 64; i++) a[i] = i;
    for (r = 0; r < 120000; r++) {
        for (i = 0; i < 63; i++) {
            p[i] = p[i] + 1;
            s += (long long)q[i];
        }
    }
    printf("ALIAS_WRITES %lld %d\n", s, a[63]);
    return 0;
}
