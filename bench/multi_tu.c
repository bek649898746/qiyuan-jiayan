/* N5 ext bench: multi_tu — 多编译单元（与 bench/multi_tu_lib.c 一起编译） */
#include <stdio.h>

long long mt_work(long long x, int k);

int main(void) {
    long long acc = 0;
    int r;
    for (r = 0; r < 160000; r++) {
        acc += mt_work((long long)r, r & 7);
    }
    printf("MULTI_TU %lld\n", acc);
    return 0;
}
