/* 锚 30 · 同名局部遮蔽（刀2140 值源位/值节点引用 优先本节点解析期绑定）
 *
 * 形态：全局静态 x 与局部 x 同名；函数内局部遮蔽全局
 * 缺陷：局部名解析到全局条目 ⟹ 读到全局值（真错码，刀2140 修的就是这个）
 */
#include <stdio.h>

static int x = 100;
static int y = 200;

static int use_local(void)
{
    int x = 5;
    return x;          /* 必须是 5，不能是 100 */
}

static int use_global(void)
{
    return x;          /* 必须是 100 */
}

int main(void)
{
    int x = 7;

    printf("main_local_eq7=%d\n", x == 7);
    printf("use_local_eq5=%d\n", use_local() == 5);
    printf("use_global_eq100=%d\n", use_global() == 100);
    printf("global_y_eq200=%d\n", y == 200);

    /* 块作用域再遮蔽 */
    {
        int x = 9;
        printf("block_eq9=%d\n", x == 9);
    }
    printf("back_eq7=%d\n", x == 7);
    return 0;
}
