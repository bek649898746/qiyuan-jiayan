/* 48: token-paste macro (incl. nested macro call) in declaration position must expand.
   Bug: `int CAT(v,1) = 5;` / `int XCAT(y,N) = 7;` were left unexpanded and parsed as prototypes -> A1004. */
#include <stdio.h>
#define CAT(a,b) a##b
#define NAME(n) var_##n
#define XCAT(a,b) CAT(a,b)
#define N 42
int main(void) {
    int CAT(v,1) = 5;
    int NAME(2) = 7;
    int XCAT(y, N) = 9;
    printf("%d %d %d\n", v1, var_2, y42);
    return 0;
}
