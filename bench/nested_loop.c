/* N5 ext bench: nested_loop — 三层嵌套循环（嵌套循环 / LICM / 提升覆盖） */
#include <stdio.h>

int main(void) {
    long long acc = 0;
    int i, j, r;
    for (r = 0; r < 80; r++) {
        for (i = 0; i < 400; i++) {
            for (j = 0; j < 400; j++) {
                acc += (long long)((i * j) & 1023) + (long long)((i + j) & 255);
            }
        }
    }
    printf("NESTED_LOOP %lld\n", acc);
    return 0;
}
