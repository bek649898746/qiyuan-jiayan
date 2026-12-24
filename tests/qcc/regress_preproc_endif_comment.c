// @EXPECTED exit:0
// @EXPECTED out:PASS
#include <stdio.h>
/* R4-D1: 条件指令名后紧跟注释 也必须识别，不得误报 A6116 */
int main(void) {
    int v = 0;
#ifdef UNDEF_MACRO_R4D1
    v = 1;
# endif /* close with comment */
    int w = 0;
#if 1 /* true */
    w = 7;
#endif/*tail*/
    if (v != 0 || w != 7) return 1;
    printf("PASS\n");
    return 0;
}
