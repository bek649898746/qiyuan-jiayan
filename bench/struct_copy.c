/* N5 ext bench: struct_copy — 32B 结构体整体复制（赋值/拷贝）+ 指针字段累加
   注：不用 32B 结构按值传参/返回 —— 实测 gcc 14.2 MinGW `-O0 -march=znver3` 在该形态会崩（与 bench 无关的 gcc bug）。 */
#include <stdio.h>

typedef struct { long long a; long long b; long long c; long long d; } Quad;

static void qadd(Quad *acc, const Quad *x) {
    acc->a += x->a;
    acc->b += x->b;
    acc->c += x->c;
    acc->d += x->d;
}

int main(void) {
    Quad base;
    Quad cur;
    Quad snap;
    int r;
    base.a = 1;
    base.b = 2;
    base.c = 3;
    base.d = 4;
    for (r = 0; r < 100000; r++) {
        cur.a = r & 15;
        cur.b = (r + 1) & 15;
        cur.c = (r + 2) & 15;
        cur.d = (r + 3) & 15;
        snap = cur;
        qadd(&base, &snap);
        base.a += (cur.a + cur.b + cur.c + cur.d) & 15;
    }
    printf("STRUCT_COPY %lld %lld %lld %lld\n", base.a, base.b, base.c, base.d);
    return 0;
}
