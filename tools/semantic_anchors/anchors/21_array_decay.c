/* 锚 21 · 数组退化与二维数组
 *
 * 形态：数组作实参退化为指针；二维数组 a2[i][j]；a2[0] 的 sizeof
 * 缺陷：数组名未退化为首元素地址（得到 stack 上数组对象地址）⟹ 传参后读到栈垃圾
 */
#include <stdio.h>

static int sum(int *arr, int n)
{
    int s = 0;
    int i;
    for (i = 0; i < n; i++) s += arr[i];
    return s;
}

static int a2[3][4] = {
    { 1, 2, 3, 4 },
    { 5, 6, 7, 8 },
    { 9, 10, 11, 12 }
};

int main(void)
{
    int a[5] = { 1, 2, 3, 4, 5 };

    printf("arr_sum_eq15=%d\n", sum(a, 5) == 15);
    printf("addr_sum_eq15=%d\n", sum(&a[0], 5) == 15);

    printf("a2_0_0=%d\n", a2[0][0] == 1);
    printf("a2_1_2=%d\n", a2[1][2] == 7);
    printf("a2_2_3=%d\n", a2[2][3] == 12);

    printf("row_size_eq16=%d\n", sizeof(a2[0]) == 16);
    printf("all_size_eq48=%d\n", sizeof(a2) == 48);
    return 0;
}
