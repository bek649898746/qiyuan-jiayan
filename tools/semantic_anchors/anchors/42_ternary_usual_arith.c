/* 42: ternary ?: result type uses C11 6.5.15 usual arithmetic conversions.
   Bug: mixed signed/unsigned arms were treated as signed int; (1?-1:0u)>0 must be 1. */
#include <stdio.h>
int main(void) {
    int c = 1, c0 = 0;
    printf("%d\n", (int)((c ? -1 : 0u) > 0));
    printf("%d\n", (int)((c0 ? -1 : 0u) > 0));
    printf("%d\n", (int)((c ? 5 : 2u) - 7 < 0));
    {
        long long l = (1 ? -1 : 0u);
        printf("%d %d\n", (int)(l > 0), (int)(l == -1));
    }
    {
        unsigned short us = 1;
        printf("%d\n", (int)((1 ? -1 : us) > 0));
    }
    return 0;
}
