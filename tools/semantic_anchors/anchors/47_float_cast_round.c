/* 47: (float) cast rounds to float32 precision, then promotes to double for use. */
#include <stdio.h>
int main(void) {
    double d = 3.7;
    printf("%d %d\n", (int)((double)(float)d == d), (int)((float)d == 3.7f));
    printf("%d %d\n", (int)((double)(float)3.7 == 3.7), (int)((double)(float)1.1 == 1.1));
    printf("%d %d\n", (int)((double)(float)d < 3.7000001), (int)((float)1.5f == 1.5));
    return 0;
}
