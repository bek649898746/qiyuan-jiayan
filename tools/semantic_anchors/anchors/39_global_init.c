/* 锚 39 · 全局初始化器（常量落到 .data）
 *
 * 形态：static int = 42 / unsigned = 0xDEADBEEF / char s[]="hello" / int arr[]={...}
 * 缺陷：全局初始化器未由 .data 装载（刀2041+2042）、或尺寸推导错
 */
#include <stdio.h>

static int           gi = 42;
static unsigned int  gu = 0xDEADBEEFu;
static char          gs[] = "hello";
static int           ga[] = { 2, 4, 6, 8 };
static double        gd = 1.5;
static const char   *gp = "world";
static short         gsh = -7;

int main(void)
{
    printf("gi_eq42=%d\n", gi == 42);
    printf("gu_eq=%d\n", gu == 0xDEADBEEFu);
    printf("gs_len_eq6=%d\n", sizeof(gs) == 6);
    printf("gs0_eqh=%d\n", gs[0] == 'h');
    printf("gs4_eqo=%d\n", gs[4] == 'o');
    printf("ga3_eq8=%d\n", ga[3] == 8);
    printf("ga_cnt_eq4=%d\n", (sizeof(ga) / sizeof(ga[0])) == 4);
    printf("gp0_eqw=%d\n", gp[0] == 'w');
    printf("gp4_eqd=%d\n", gp[4] == 'd');
    printf("gd_eq15=%d\n", gd > 1.49 && gd < 1.51);
    printf("gsh_eqneg7=%d\n", gsh == -7);
    return 0;
}
