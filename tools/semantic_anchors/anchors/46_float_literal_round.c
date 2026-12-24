/* 46: f/F suffixed floating literal has float (float32) precision (C11 6.4.4.2). */
#include <stdio.h>
int main(void) {
    float f = 3.7f;
    float g = 0.1f;
    printf("%d %d\n", (int)(f == 3.7f), (int)(g == 0.1f));
    printf("%d %d\n", (int)((double)f == 3.7), (int)((double)g == 0.1));
    return 0;
}
