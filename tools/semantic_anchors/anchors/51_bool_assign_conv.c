/* 51: _Bool assignment-conversion normalization on all shared targets (C11 6.3.1.2):
   struct member assign / aggregate init / array element assign / function param & return /
   global scalar init / pointer deref store / pointer arithmetic store / ++ and -- on local,
   member, array and deref targets, plus typedef _Bool aliases and adjacent _Bool bitfields. */
#include <stdio.h>
typedef _Bool B;
struct S { _Bool b; _Bool a[2]; _Bool *p; int y; };
struct SB { B b; B a[2]; B *p; int y; };
struct BF { _Bool b:1; _Bool c:1; };
_Bool g = 2;
_Bool ga[2] = {3, 0};
_Bool gp[4];
_Bool *getgp(void) { return gp; }
int take(_Bool p) { return (int)p; }
_Bool give(void) { return 5; }
int main(void) {
    struct S s = {0};
    struct S t = {2, {3, 0}, 0, 7};
    struct S d = { .b = 3, .a = {2, 0}, .y = 4 };
    struct SB sb = {0};
    struct SB tb = {2, {3, 0}, 0, 5};
    _Bool x = 0;
    _Bool arr[2] = {2, 0};
    _Bool *p = &x;
    B bv = 3;
    s.b = 3; s.a[0] = 2; s.a[1] = 0; s.p = &x; *s.p = 7;
    sb.b = 3; sb.a[0] = 2; sb.a[1] = 0; sb.p = &x; *sb.p = 6;
    *p = 5;
    arr[0] = 2; arr[1] = 0;
    printf("%d %d\n", (int)s.b, s.y);
    printf("%d %d %d %d %d\n", (int)t.b, (int)t.a[0], (int)t.a[1], t.y, (int)*s.p);
    printf("%d %d %d\n", (int)d.b, (int)d.a[0], d.y);
    printf("%d %d %d %d %d\n", (int)sb.b, (int)sb.a[0], (int)sb.p[0], (int)tb.b, (int)tb.a[0]);
    printf("%d %d %d\n", (int)arr[0], (int)arr[1], (int)x);
    printf("%d %d %d %d %d\n", (int)g, (int)ga[0], (int)ga[1], take(5), (int)give());
    printf("%d %d\n", (int)bv, (int)(_Bool)9);

    _Bool pa[4] = {0};
    _Bool *pp = pa;
    *(pp + 1) = 7;
    pp[2] = -3;
    *(1 + pp) = 2;
    *pp++ = 5;
    *(pp += 1) = 3;
    printf("pa %d %d %d %d %d\n", (int)pa[0], (int)pa[1], (int)pa[2], (int)pa[3], (int)(pp == pa + 1));
    printf("pa2 %d %d\n", (int)pa[2], (int)pa[3]);
    *(getgp() + 2) = 4;
    printf("gp %d %d\n", (int)gp[1], (int)gp[2]);

    _Bool ib = 1, ic = 0, id = 1, ie = 0;
    printf("inc %d ", (int)(ib++)); printf("%d\n", (int)ib);
    printf("dec %d ", (int)(ic--)); printf("%d\n", (int)ic);
    printf("pre %d ", (int)(++id)); printf("%d\n", (int)id);
    printf("pre2 %d ", (int)(--ie)); printf("%d\n", (int)ie);
    struct S incs = {0};
    incs.b = 0; incs.a[0] = 1; incs.a[1] = 0;
    printf("incm %d ", (int)(incs.b++)); printf("%d\n", (int)incs.b);
    printf("incm2 %d ", (int)(incs.a[0]--)); printf("%d\n", (int)incs.a[0]);
    printf("incm3 %d ", (int)(++incs.a[1])); printf("%d\n", (int)incs.a[1]);
    _Bool ia[2] = {0, 1};
    printf("inca %d ", (int)(ia[0]++)); printf("%d\n", (int)ia[0]);
    printf("inca2 %d ", (int)(--ia[1])); printf("%d\n", (int)ia[1]);
    _Bool zx = 1; _Bool *zp = &zx;
    printf("incp %d ", (int)((*zp)--)); printf("%d\n", (int)zx);
    printf("incp2 %d ", (int)(++(*zp))); printf("%d\n", (int)zx);
    _Bool cw = 1, *cpw = &cw;
    *cpw = 7; printf("comma %d ", (int)cw);
    cw = 1; (*cpw) += 1; printf("%d ", (int)cw);
    cw = 0; printf("%d ", (int)(++(*cpw))); printf("%d ", (int)cw);
    cw = 1; printf("%d ", (int)((*cpw)--)); printf("%d\n", (int)cw);
    B bz = 1, *bpz = &bz;
    *bpz = 7; printf("comma2 %d ", (int)bz);
    bz = 0; (*bpz)++; printf("%d ", (int)bz);
    bz = 1; --(*bpz); printf("%d\n", (int)bz);
    typedef B *PB;
    B bz2 = 1; PB pz2 = &bz2; *pz2 = 5; (*pz2) += 1;
    printf("comma3 %d\n", (int)bz2);

    struct BF bf = {0};
    bf.b = 1; printf("bf %d %d %d\n", (int)bf.b, (int)bf.c, (int)sizeof(struct BF));
    bf.c = 1; printf("bf2 %d %d\n", (int)bf.b, (int)bf.c);
    bf.b = 0; printf("bf3 %d %d\n", (int)bf.b, (int)bf.c);
    bf.b = 5; printf("bf4 %d %d\n", (int)bf.b, (int)bf.c);
    _Bool parr[2] = {0};
    _Bool (*ppa)[2] = &parr;
    (*ppa)[0] = 7; printf("pta %d ", (int)parr[0]);
    (*ppa)[1] = 1; (*ppa)[1] += 1; printf("%d ", (int)parr[1]);
    parr[1] = 0; printf("%d ", (int)(++(*ppa)[1])); printf("%d ", (int)parr[1]);
    parr[1] = 1; (*ppa)[1]--; printf("%d\n", (int)parr[1]);
    _Bool carr[2] = {0}, (*cpa)[2] = &carr;
    (*cpa)[0] = 7; printf("ptc %d ", (int)carr[0]);
    carr[0] = 1; (*cpa)[0] -= 1; printf("%d ", (int)carr[0]);
    carr[0] = 0; printf("%d ", (int)((*cpa)[0]++)); printf("%d\n", (int)carr[0]);
    return 0;
}
