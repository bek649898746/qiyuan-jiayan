/* 锚 41 · 裸 char 的默认符号性（2026-12-11 语义锚新发现）
 *
 * 事实：C 标准规定 `char` 的符号性为**实现定义**（C11 6.2.5p15）。
 *       x86-64 上的 gcc 与 MSVC 都取 **signed**；ARM GCC 取 unsigned。
 *       本锚要求 qcc 与 gcc 一致（项目目标是「与 gcc 逐字节/逐行为对齐」）。
 *
 * 实测（qcc_zh_v2.exe sha8=59A20204，2026-12-11 04:24）：
 *       `char c = -5;  c < 0`  ⟹ gcc 1 / qcc **0**
 *       `char c = -5;  c == -5` ⟹ gcc 1 / qcc **0**
 *       而 `signed char` ✓、`unsigned char` ✓ ⟹ 问题只在**裸 char**
 *       结构体成员、数组元素同错（不是布局问题：us 与 c 的偏移无重叠）
 *
 * 影响：任何依赖 `char` 符号性的比较/扩展都会静默出错。
 */
#include <stdio.h>

struct S { char c; };
static char g_c = -5;
static char g_arr[2] = { -5, 100 };

int main(void)
{
    char          c0 = -5;      /* 裸 char */
    signed char   c1 = -5;
    unsigned char c2 = 250u;
    struct S s;
    char loc[2];

    s.c = -5;
    loc[0] = -5;
    loc[1] = 100;

    /* ① 局部裸 char */
    printf("1 local_lt0=%d\n", c0 < 0);
    printf("2 local_eqneg5=%d\n", c0 == -5);

    /* ② 对照：signed / unsigned 必须都对（证明不是通例性问题） */
    printf("3 schar_lt0=%d\n", c1 < 0);
    printf("4 uchar_gt127=%d\n", c2 > 127u);

    /* ③ 结构体成员裸 char */
    printf("5 struct_lt0=%d\n", s.c < 0);

    /* ④ 数组元素裸 char */
    printf("6 arr0_lt0=%d\n", loc[0] < 0);
    printf("7 arr1_eq100=%d\n", loc[1] == 100);

    /* ⑤ 全局裸 char */
    printf("8 global_lt0=%d\n", g_c < 0);
    printf("9 garr0_lt0=%d\n", g_arr[0] < 0);

    /* ⑥ 转 int 时是否符号扩展 */
    printf("10 widen_neg=%d\n", (int)c0 == -5);
    printf("11 widen_lt0=%d\n", (int)c0 < 0);
    return 0;
}
