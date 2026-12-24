/* 锚 31 · 静态基发射（刀2121 静态基按登记快照发射 / 缺捌 满丁）
 *
 * 形态：static 数组 / static 结构体，按下标或成员访问
 * 缺陷：静态基重跑 legacy、或按「值」而不是「地址」发射 ⟹ 读到错误位置
 */
#include <stdio.h>

static int arr[5] = { 1, 2, 3, 4, 5 };
static struct { int a; int b; } sg = { 10, 20 };
static char msg[6] = { 'a', 'b', 'c', 'd', 'e', 0 };

int main(void)
{
    int i;
    int ok = 1;

    printf("a2_eq3=%d\n", arr[2] == 3);
    printf("sg_a_eq10=%d\n", sg.a == 10);
    printf("sg_b_eq20=%d\n", sg.b == 20);
    printf("msg1_eqb=%d\n", msg[1] == 'b');
    printf("msglen=%d\n", msg[5] == 0);

    for (i = 0; i < 5; i++) {
        if (arr[i] != i + 1) ok = 0;
    }
    printf("loop_ok=%d\n", ok);
    return 0;
}
