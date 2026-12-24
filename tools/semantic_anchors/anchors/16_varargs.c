/* 锚 16 · 可变参数（va_list）
 *
 * 形态：int sum(int n, ...) + va_start/va_arg/va_end
 * 缺陷：变参栈偏移错、int 提升规则处理错
 * 说明：若 qcc 不支持则报 COMPILE-FAIL —— 那也是有效信息（语言特性缺口），不是错值
 */
#include <stdio.h>
#include <stdarg.h>

static int sum(int n, ...)
{
    va_list ap;
    int s = 0;
    int i;

    va_start(ap, n);
    for (i = 0; i < n; i++) s += va_arg(ap, int);
    va_end(ap);
    return s;
}

int main(void)
{
    printf("s3_eq6=%d\n", sum(3, 1, 2, 3) == 6);
    printf("s5_eq150=%d\n", sum(5, 10, 20, 30, 40, 50) == 150);
    printf("s0_eq0=%d\n", sum(0) == 0);
    return 0;
}
