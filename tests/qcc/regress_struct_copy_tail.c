// @EXPECTED exit:0
// @EXPECTED out:PASS
#include <stdio.h>
/* R4-D3: 结构体整块拷贝 1/2/3 字节尾（深利 8+4+2+1 精确块）—
   变量赋值 / 解引用写 / 数组元素写 × sizeof 1..21 非 4 倍数 */
#define MK(N) \
typedef struct { unsigned char b[N]; } T##N; \
int chk##N(void) { \
    T##N a, c, arr[2]; T##N *p; int i; \
    for (i = 0; i < N; i++) a.b[i] = (unsigned char)(i + 1); \
    for (i = 0; i < N; i++) c.b[i] = 0; \
    c = a; \
    for (i = 0; i < N; i++) if (c.b[i] != (unsigned char)(i + 1)) return N; \
    p = &arr[0]; for (i = 0; i < N; i++) arr[0].b[i] = 7; \
    *p = a; \
    for (i = 0; i < N; i++) if (arr[0].b[i] != (unsigned char)(i + 1)) return N + 100; \
    arr[1] = a; \
    for (i = 0; i < N; i++) if (arr[1].b[i] != (unsigned char)(i + 1)) return N + 200; \
    return 0; \
}
MK(1) MK(2) MK(3) MK(4) MK(5) MK(6) MK(7) MK(8) MK(9) MK(10) MK(11) MK(13) MK(15) MK(21)
int main(void) {
    int r;
    r = chk1(); if (r) return 1;
    r = chk2(); if (r) return 2;
    r = chk3(); if (r) return 3;
    r = chk4(); if (r) return 4;
    r = chk5(); if (r) return 5;
    r = chk6(); if (r) return 6;
    r = chk7(); if (r) return 7;
    r = chk8(); if (r) return 8;
    r = chk9(); if (r) return 9;
    r = chk10(); if (r) return 10;
    r = chk11(); if (r) return 11;
    r = chk13(); if (r) return 13;
    r = chk15(); if (r) return 15;
    r = chk21(); if (r) return 21;
    printf("PASS\n");
    return 0;
}
