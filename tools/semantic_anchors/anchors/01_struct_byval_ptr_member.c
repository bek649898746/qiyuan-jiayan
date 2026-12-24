/* 锚 01 · 结构体按值传参 + 指针成员下标
 *
 * 形态：struct L { u32 *aHash; ... };  u32 g(struct L s, int i) { return s.aHash[i]; }
 * 缺陷：成员下标的元素宽取了「字段声明宽」（指针=8），没有取「指针所指类型的宽」（u32=4）
 *        ⟹ s.aHash[i] 按 8 缩放 ⟹ 从第 2 个起越界读
 * 已知：qcc 曾给 11 33 <越界垃圾>（gcc: 11 22 33 44）
 * 注意：一律用 `== 期望值` 输出 0/1 —— 绝不把内存垃圾打进输出（会破坏确定性）
 */
#include <stdio.h>

typedef unsigned int u32;

struct L { u32 *aHash; u32 *aPgno; };

static u32 g(struct L s, int i) { return s.aHash[i]; }

int main(void)
{
    u32 a[4] = { 11u, 22u, 33u, 44u };
    struct L s;
    s.aHash = a;
    s.aPgno = a;

    printf("g0_eq11=%d\n", g(s, 0) == 11u);
    printf("g1_eq22=%d\n", g(s, 1) == 22u);
    printf("g2_eq33=%d\n", g(s, 2) == 33u);
    printf("g3_eq44=%d\n", g(s, 3) == 44u);
    return 0;
}
