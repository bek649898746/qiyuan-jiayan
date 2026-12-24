#include <stdio.h>
/* bench v2: stack push/pop and frame array access intensity */
static int work(int seed) {
    int a[16];
    int i, s = seed;
    for (i = 0; i < 16; i++) a[i] = s + i * 7;
    for (i = 0; i < 16; i++) s += a[i] ^ (a[(i * 3) & 15] + i);
    return s;
}
int main(void) {
    int i, acc = 0;
    for (i = 0; i < 1000000; i++) acc = (acc + work(i)) & 0xffffff;
    printf("%d\n", acc);
    return 0;
}
