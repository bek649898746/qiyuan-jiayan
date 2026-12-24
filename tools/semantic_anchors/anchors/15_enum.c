/* 锚 15 · 枚举（enum）取值与宽度
 *
 * 形态：enum E { A = 1, B = 5, C = 10 };
 * 缺陷：枚举常量未按声明值登记；enum 变量与 int 比较失配
 */
#include <stdio.h>

enum E { EA = 1, EB = 5, EC = 10 };

int main(void)
{
    enum E e = EB;

    printf("EA_eq1=%d\n", EA == 1);
    printf("EC_eq10=%d\n", EC == 10);
    printf("e_eq5=%d\n", e == 5);
    printf("size_eq4=%d\n", sizeof(enum E) == 4);

    /* switch 用枚举 */
    switch (e) {
    case EA: printf("sw_a=%d\n", 0); break;
    case EB: printf("sw_b=%d\n", 1); break;
    default: printf("sw_d=%d\n", 0); break;
    }
    return 0;
}
