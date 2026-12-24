/* 43: sizeof((T)expr) — parenthesised cast expression inside sizeof (C11 6.5.3.4).
   Bug: parsed as type-name then left trailing tokens (A1004) / wrong sizes. */
#include <stdio.h>
typedef long long ll;
int main(void) {
    char c = 1;
    printf("%d %d %d %d\n", (int)sizeof((char)1), (int)sizeof((short)1),
           (int)sizeof((int)1), (int)sizeof((ll)1));
    printf("%d %d %d\n", (int)sizeof((float)1), (int)sizeof((double)1),
           (int)sizeof((char *)0));
    printf("%d %d %d %d\n", (int)sizeof(-c), (int)sizeof(+c),
           (int)sizeof((char)c), (int)sizeof((unsigned char)1));
    printf("%d\n", (int)sizeof((long long)1));
    return 0;
}
