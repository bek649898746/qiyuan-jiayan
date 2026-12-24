// @EXPECTED exit:0
// @EXPECTED out:PASS
#include <stdio.h>
/* R4-D8: C23 #elifdef / #elifndef 六副本统一（词法/包含侧/行申/宏展开/副组/掩建） */
#define PICK_A 1
#define F(x) (x + 100)
#if 0
#elifdef PICK_A
#undef F
#define F(x) (x + 1)
#endif
int main(void) {
    int v = -1;
#if defined(NOPE)
    v = 0;
#elifdef PICK_A
    v = 1;
#elifdef PICK_B
    v = 2;
#else
    v = 3;
#endif
    int w = -1;
#if defined(NOPE)
    w = 0;
#elifndef PICK_A
    w = 1;
#elifndef NOPE2
    w = 2;
#else
    w = 3;
#endif
    if (v != 1 || w != 2 || F(5) != 6) return 3;
    printf("PASS\n");
    return 0;
}
