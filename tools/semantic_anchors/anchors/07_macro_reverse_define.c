/* 锚 07 · 对象宏「反向展开」（C99 6.10.3）
 *
 * 形态：先声明变量，后出现同名 #define
 * 缺陷：把后文的 #define 反向应用到前文 ⟹ `int a = 1;` 被改写成 `int 2 = 1;`
 *       表现是「本锚根本编不过」或「前文值被篡改」
 * 注意：本锚的判据是「能编过 + 宏之后等于 2」；若 COMPILE-FAIL 则此缺陷存在
 */
#include <stdio.h>

int a = 1;

#define a 2

int main(void)
{
    /* 宏可见处：a 应展开为 2 */
    printf("after_define_eq2=%d\n", a == 2);

    /* 前文声明若被反向改写，此文件编不过 —— 走到这里就证明前文未被改写 */
    printf("reachable=%d\n", 1);
    return 0;
}
