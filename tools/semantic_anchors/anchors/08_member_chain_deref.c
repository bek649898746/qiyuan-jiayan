/* 锚 08 · 成员链解引用层数
 *
 * 形态：(*p)->f / p->in->v / 结构体数组元素作基
 * 缺陷：少解一层或多解一层（免解标被误置）⟹ 读到地址而不是值，或读到错误偏移
 * 来源：git/environment.c 的 (*c)->buf、formdata.c 的 (*p)->f（§五十九 / §六十）
 */
#include <stdio.h>

struct Inner { int v; int w; };
struct Outer { struct Inner *in; int tag; };

int main(void)
{
    struct Inner i1;
    struct Outer o;
    struct Outer *po;

    i1.v = 7;
    i1.w = 8;
    o.in = &i1;
    o.tag = 99;
    po = &o;

    printf("dot_chain=%d\n", (*po).in->v == 7);      /* 7 */
    printf("arrow_chain=%d\n", po->in->v == 7);      /* 7 */
    printf("arrow_w=%d\n", po->in->w == 8);          /* 8 */
    printf("tag=%d\n", po->tag == 99);               /* 99 */

    /* 二级指针：(*pp)->v */
    {
        struct Outer *pp = po;
        struct Outer **ppp = &pp;
        printf("dbl_deref=%d\n", (*ppp)->in->v == 7);   /* 7 */
    }
    return 0;
}
