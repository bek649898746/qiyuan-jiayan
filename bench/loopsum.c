#include <stdio.h>
int main(void) {
    long long i;
    long long s = 0;
    for (i = 0; i < 200000000; i++) s += (i & 7);
    printf("LOOPSUM %lld\n", s);
    return (int)(s & 255);
}
