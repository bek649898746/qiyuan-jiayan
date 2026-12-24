#include <stdio.h>
/* bench v2: bit ops / shifts / mul-div intensity */
int main(void) {
    unsigned int x = 123456789u;
    unsigned int s = 0;
    int i;
    for (i = 0; i < 20000000; i++) {
        x = (x << 5) | (x >> 27);
        x ^= (unsigned int)(i * 40503);
        s += (x & 255u) + ((x >> 8) & 255u);
        if ((i & 31) == 0) s += (unsigned int)(i / 7 + i % 13);
    }
    printf("%u\n", s);
    return 0;
}
