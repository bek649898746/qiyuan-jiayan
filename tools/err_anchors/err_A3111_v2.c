// @EXPECTED err:A3111
/* D2 distinct trigger form (for1) for A3111 (2026-12-19) */
#include <stdio.h>

 
int main(void) {
遍 (整 循次 = 0; 循次 < 1; 循次++) {

    int x = 42;
    存期 a;
    存期 b: a;
    借用 存期 a x;    
    借用 存期 b x;    
    放还 x;
    printf("PASS\n");
    return 0;

    }
    返 0;
}
