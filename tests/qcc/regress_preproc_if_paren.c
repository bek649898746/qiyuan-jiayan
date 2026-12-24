// @EXPECTED exit:0
// @EXPECTED out:PASS
#include <stdio.h>
/* R4-D2: #if( / #elif( 紧贴括号 必须被计数；漏计 会 让 假分支 泄漏 或 静默 错值 */
int main(void) {
#if(0)
    this_symbol_does_not_exist_r4d2();
#endif
    int v = -1;
#if 0
    v = 0;
#elif(1)
    v = 1;
#else
    v = 2;
#endif
    if (v != 1) return 2;
    printf("PASS\n");
    return 0;
}
