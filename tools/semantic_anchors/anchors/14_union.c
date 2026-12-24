/* 锚 14 · 联合体（union）成员重叠
 *
 * 形态：union { unsigned int i; unsigned char b[4]; }
 * 缺陷：union 成员未共享同一存储 / sizeof 按 max 而不是按成员
 * 说明：字节序按本机（gcc 与 qcc 同平台，只要一致即可）
 */
#include <stdio.h>

union U { unsigned int i; unsigned char b[4]; };

int main(void)
{
    union U u;

    u.i = 0x04030201u;

    printf("size_eq4=%d\n", sizeof(union U) == 4);
    printf("b0_eq1=%d\n", u.b[0] == 0x01u);
    printf("b1_eq2=%d\n", u.b[1] == 0x02u);
    printf("b3_eq4=%d\n", u.b[3] == 0x04u);

    /* 反向：经字节写再经整数读 */
    u.b[0] = 0xFFu;
    printf("i_low_ff=%d\n", (u.i & 0xFFu) == 0xFFu);
    return 0;
}
