/* 49: comma-expression side effect as RHS of *p++ = ... inside a loop (IR capture window must keep it).
   Bug: IR mode dropped the left assignment of the comma for float* deref store inside loops. */
#include <stdio.h>
int main(void) {
    int a[4]; int x = 0; int *p = a; int i;
    for (i = 0; i < 4; i++) *p++ = (x = x + i, x);
    printf("%d %d %d %d | %d\n", a[0], a[1], a[2], a[3], x);
    float f = 0; float fb[2]; float *fp = fb; int j;
    for (j = 0; j < 2; j++) *fp++ = (f = j + 1.5, f);
    printf("%d %d %d\n", (int)fb[0], (int)fb[1], (int)f);
    fp = fb;
    for (j = 0; j < 2; j++) *fp++ = (float)(j + 2);
    printf("%d %d\n", (int)fb[0], (int)fb[1]);
    return 0;
}
