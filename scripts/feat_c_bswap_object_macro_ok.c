/* feat_c_bswap_object_macro_ok.c — 对象宏在「文件后部出现任意函数宏」时丢失 (刀2030 根治 2026-12-07)
   病灶 (git compat/bswap.h 真实形态): include guard 内 `#undef bswap32` → 条件块 `#define bswap32 git_bswap32`
   + 后文任意 `#define 名(...)` 函数宏 ⟹ 掩建(段扫描) 的「源码序已见」不含前插段(-D/内建头)的宏
   ⟹ `#if defined(_WIN32)` 判「确定假」⟹ 同块 `#define bswap32` 不重放 ⟹ bswap32 永久丢失 ⟹ A1001。
   修法: 掩建 起手 把 定义点 < 副组段基 的对象宏/函数宏 预置为「已见」(C 语义: -D 在用户源之前)。
   本锚: guard + undef + 条件 define + 后部函数宏 + 调用点 运行时取值。 */
// @EXPECTED out:v=8
// @EXPECTED exit:0
#include <stdio.h>

#ifndef ANCHOR_BSWAP_H
#define ANCHOR_BSWAP_H

static inline unsigned int anchor_sw32(unsigned int v) { return v; }

#undef bswap32

#if defined(_WIN32)
#define bswap32 anchor_sw32
static inline unsigned int anchor_bswap32(unsigned int x) { return anchor_sw32(x); }
#endif

#endif /* ANCHOR_BSWAP_H */

/* 后部任意函数宏 —— 曾使 掩建 把上面的条件块判假、bswap32 丢失 */
#define ANCHOR_FN(x) ((x) + 1)

int main(void)
{
    printf("v=%u\n", (unsigned)ANCHOR_FN((int)bswap32(7)));
    return 0;
}
