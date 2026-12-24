// R-POSTINC-MEMO · 复合赋值左值只求值一次（C11 6.5.16.2）—— 双编译器同源对照探针。
//
// 用途：`scripts/check_elf_lua_run.py` 里**同一份源**分别由
//   ① 甲言 `-c --target=elf` 编译 → gcc 链接；② gcc 直接编译；
// 各跑一次，**stdout 必须逐字节相同**。这样判据不再依赖「锚内写死的期望值」，
// 而是当场用 gcc 当 oracle —— 审计点名的「缺 *(p++) += k / b[i++] += k /
// (p++)->f += k 与 gcc 对照的探针」由此闭合。
//
// 每个探针同时断言 **指针/下标走位** 与 **写入位置的值**：双自增的两种症状
// （多走一格 / 写错元素）都能被抓住。
#include <stdio.h>

struct S { int f; int g; };

static int f22(int a0, int a1, int a2, int a3, int a4, int a5, int a6, int a7, int a8, int a9, int a10, int a11, int a12, int a13, int a14, int a15, int a16, int a17, int a18, int a19, int a20, int a21) { return a21; }

int main(void) {
    /* ① 后缀 `*(p++) += k` —— 连做两次：每次只前进一格，且写到当次元素 */
    {
        int a[4] = {0, 0, 0, 0};
        int *p = a;
        *(p++) += 3;
        printf("1: p-a=%d a[0]=%d a[1]=%d\n", (int)(p - a), a[0], a[1]);
        *(p++) += 4;
        printf("2: p-a=%d a[0]=%d a[1]=%d a[2]=%d\n",
               (int)(p - a), a[0], a[1], a[2]);
    }
    /* ② 下标 `b[i++] += k` */
    {
        int b[4] = {0, 0, 0, 0};
        int i = 0;
        b[i++] += 6;
        printf("3: i=%d b[0]=%d b[1]=%d\n", i, b[0], b[1]);
        b[i++] += 8;
        printf("4: i=%d b[0]=%d b[1]=%d\n", i, b[0], b[1]);
    }
    /* ③ 箭头成员 `(p++)->f += k` */
    {
        struct S a[4];
        struct S *p = a;
        int k;
        for (k = 0; k < 4; k++) { a[k].f = 0; a[k].g = 0; }
        (p++)->f += 5;
        printf("5: p-a=%d a[0].f=%d a[1].f=%d\n", (int)(p - a), a[0].f, a[1].f);
    }
    /* ④ 前置 `*++q += k` —— 先走位再写 */
    {
        int a[4] = {0, 0, 0, 0};
        int *q = a;
        *++q += 9;
        printf("6: q-a=%d a[1]=%d a[0]=%d\n", (int)(q - a), a[1], a[0]);
    }
    /* ⑤ 简单赋值同形（原就正确，防回归） */
    {
        struct S a[4];
        struct S *q = a;
        int k;
        for (k = 0; k < 4; k++) { a[k].f = 0; a[k].g = 0; }
        ((q++)->g) = 7;
        printf("7: q-a=%d a[0].g=%d\n", (int)(q - a), a[0].g);
    }
    /* ⑥ 纯读基线 */
    {
        int a[3] = {10, 20, 30};
        int *p = a;
        int v = *(p++);
        printf("8: v=%d p-a=%d\n", v, (int)(p - a));
    }
    /* ⑦ 复合赋值 + 带副作用 RHS —— 左值仍只求值一次 */
    {
        int a[4] = {0, 0, 0, 0};
        int *p = a;
        int k = 2;
        a[0] = 1;
        *(p++) += (k += 3);
        printf("9: p-a=%d a[0]=%d k=%d\n", (int)(p - a), a[0], k);
    }
    /* ⑧ 嵌套在索引/指针算术里的 ++ —— 左值子树必须整体只求值一次
       （`a[i++ + 1] += k` / `*(b + j++) += k` / `a[(i++)+1] += k`） */
    {
        int a[4] = {0, 0, 0, 0};
        int i = 0;
        a[i++ + 1] += 7;
        printf("10: i=%d a[1]=%d a[2]=%d\n", i, a[1], a[2]);
    }
    {
        int b[4] = {0, 0, 0, 0};
        int j = 0;
        *(b + j++) += 5;
        printf("11: j=%d b[0]=%d b[1]=%d\n", j, b[0], b[1]);
    }
    {
        int a[4] = {0, 0, 0, 0};
        int i = 0;
        a[(i++) + 1] += 9;
        printf("12: i=%d a[1]=%d a[2]=%d\n", i, a[1], a[2]);
    }
    /* ⑨ 深链：左值子树 >=16 层 —— 原 `备槽扫` 有 `深 > 12` 硬截断，
       底下那个 ++ 拿不到 `__pinc_` 槽 ⟹ 备忘不启用 ⟹ 双自增 + 写错元素。
       （gcc: 13 行 i=1 a[0]=7 a[1]=0 / 14 行 j=1 b[0]=5 b[1]=0） */
    {
        int a[4] = {0, 0, 0, 0};
        int i = 0;
        a[i++ + 0 + 0 + 0 + 0 + 0 + 0 + 0 + 0 + 0 + 0 + 0 + 0 + 0 + 0 + 0 + 0] += 7;
        printf("13: i=%d a[0]=%d a[1]=%d\n", i, a[0], a[1]);
    }
    {
        int b[4] = {0, 0, 0, 0};
        int j = 0;
        *(b + j++ + 0 + 0 + 0 + 0 + 0 + 0 + 0 + 0 + 0 + 0 + 0 + 0 + 0 + 0 + 0 + 0 + 0 + 0 + 0 + 0 + 0 + 0 + 0 + 0 + 0 + 0 + 0 + 0 + 0 + 0 + 0 + 0 + 0 + 0 + 0 + 0 + 0 + 0 + 0 + 0) += 5;
        printf("14: j=%d b[0]=%d b[1]=%d\n", j, b[0], b[1]);
    }
    /* ⑩ 调用节点 实参 22 个 —— 第 21 个实参里的 ++ 落在 AST 溢出槽（取子 20..255）
       原 `备槽扫` 写死 `子N < 20` ⟹ 漏掉 ⟹ 双自增（实测 i=2 arr0=0 arr1=7，gcc i=1 arr0=7） */
    {
        int arr[4] = {0, 0, 0, 0};
        int i = 0;
        arr[f22(0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, i++)] += 7;
        printf("15: i=%d arr[0]=%d arr[1]=%d\n", i, arr[0], arr[1]);
    }
    return 0;
}
