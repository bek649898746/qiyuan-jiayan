#include <stdio.h>
static int calc(int x) {
    int i;
    int s = x;
    for (i = 0; i < 16; i++) {
        s = (s + i * 3) ^ (s >> 1);
        if (s & 1) s += 7; else s -= 5;
    }
    return s;
}
int main(void) {
    int i;
    int acc = 0;
    for (i = 0; i < 1000000; i++) acc = (acc + calc(i)) & 65535;
    printf("%d\n", acc);
    return 0;
}
