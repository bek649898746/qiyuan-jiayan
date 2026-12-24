/* 50: _Bool pointer initializer / comma pointer / array initializer normalization (C11 6.3.1.2).
   Regression: `_Bool *p = &x;` was rewritten to (1) by _Bool scalar normalization; `_Bool a[2] = {2,3}` stayed 2,3. */
#include <stdio.h>
_Bool garr[2] = {2, 3};
static _Bool gsa[2] = {3, -1};
int main(void) {
    _Bool x = 1;
    _Bool *p = &x;
    printf("p %d %d\n", p == &x, (int)*p);
    _Bool y = 1, *q = &y;
    printf("q %d %d\n", q == &y, (int)*q);
    _Bool a[2] = {2, 3};
    printf("a %d %d\n", (int)a[0], (int)a[1]);
    _Bool b[2] = {0.5, 0.0};
    printf("b %d %d\n", (int)b[0], (int)b[1]);
    _Bool m[2][2] = {{2, 0}, {3, -1}};
    printf("m %d %d %d %d\n", (int)m[0][0], (int)m[0][1], (int)m[1][0], (int)m[1][1]);
    static _Bool sa[2] = {2, 0};
    static _Bool sx = 3;
    printf("sa %d %d %d\n", (int)sa[0], (int)sa[1], (int)sx);
    _Bool c[2] = {1, 2}, *r = &c[0];
    printf("c %d %d %d\n", (int)c[0], (int)c[1], r == &c[0]);
    _Bool *pa[2] = {&x, &y};
    printf("pa %d %d\n", pa[0] == &x, (int)*pa[1]);
    printf("g %d %d %d %d\n", (int)garr[0], (int)garr[1], (int)gsa[0], (int)gsa[1]);
    return 0;
}
