/* 锚 24 · sizeof 与结构体对齐
 *
 * 形态：char+int / char+double / char+short+int 的结构体尺寸
 * 缺陷：对齐未按最大成员对齐；填充字节数算错
 * 说明：全部按 x86-64 Windows(gcc 默认对齐) 的期望，gcc 现场基线也是同一台机器 ⟹ 只要两边一致即可
 */
#include <stdio.h>

struct A { char c; int i; };            /* 1 + pad3 + 4 = 8  */
struct B { char c; double d; };         /* 1 + pad7 + 8 = 16 */
struct C { char c; short s; int i; };   /* 1 + pad1 + 2 + 4 = 8 */
struct D { int a; char b; };            /* 4 + 1 + pad3 = 8 */

int main(void)
{
    printf("sizeA_eq8=%d\n", sizeof(struct A) == 8);
    printf("sizeB_eq16=%d\n", sizeof(struct B) == 16);
    printf("sizeC_eq8=%d\n", sizeof(struct C) == 8);
    printf("sizeD_eq8=%d\n", sizeof(struct D) == 8);

    printf("size_char=%d\n", sizeof(char) == 1);
    printf("size_short=%d\n", sizeof(short) == 2);
    printf("size_int=%d\n", sizeof(int) == 4);
    printf("size_ll=%d\n", sizeof(long long) == 8);
    printf("size_ptr=%d\n", sizeof(void *) == 8);
    return 0;
}
