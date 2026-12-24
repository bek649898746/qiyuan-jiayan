/* 锚 25 · 类型限定符 const / volatile
 *
 * 形态：const 变量、volatile 变量、const 指针、指向 const 的指针
 * 缺陷：限定符被丢弃 ⟹ volatile 被优化掉（本编译器无优化，但仍测登记）；const 语义错
 */
#include <stdio.h>

volatile int g_v = 6;

int main(void)
{
    const int c = 5;
    volatile int v = 7;
    int arr[3];
    const int *pc;
    int *const cp = arr;

    arr[0] = 1;
    arr[1] = 2;
    arr[2] = 3;
    pc = arr;

    printf("c_eq5=%d\n", c == 5);
    printf("v_eq7=%d\n", v == 7);
    printf("gv_eq6=%d\n", g_v == 6);
    printf("pc1_eq2=%d\n", pc[1] == 2);
    printf("cp2_eq3=%d\n", cp[2] == 3);

    /* volatile 连读三次应一致（无优化下必然成立，防将来加了优化后的回归） */
    v = 9;
    printf("v3=%d\n", (v == 9) + (v == 9) + (v == 9) == 3);
    return 0;
}
