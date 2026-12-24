/* T1-2 回归探针: call-rooted 2D 下标 mk()[0][1] 等形态
   判据: legacy / QCC_CODEGEN=ir 与 gcc -O0 输出+退出码逐字一致 */
#include <stdio.h>
static int B[2][3] = {{10,20,30},{40,50,60}};
int **mk(void) { static int *rows[2]; rows[0]=B[0]; rows[1]=B[1]; return rows; }
int *mk1(void) { return B[0]; }
char *mkc(void) { return (char*)B; }
int main(void) {
    int ok = 1;
    int **p = mk();
    int a = mk()[0][0];
    int b = mk()[0][1];
    int c = mk()[1][2];
    int d = mk1()[2];
    int e = p[0][1];
    if (a != 10) { printf("a=%d ", a); ok = 0; }
    if (b != 20) { printf("b=%d ", b); ok = 0; }
    if (c != 60) { printf("c=%d ", c); ok = 0; }
    if (d != 30) { printf("d=%d ", d); ok = 0; }
    if (e != 20) { printf("e=%d ", e); ok = 0; }
    printf("MK ok=%d a=%d b=%d c=%d d=%d\n", ok, a, b, c, d);
    return ok ? 0 : 1;
}
