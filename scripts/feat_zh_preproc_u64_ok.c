/* feat_zh_preproc_u64_ok.c — #if 求值器 的 字面量 类型宽度 (R1474 2026-11-24)
   病灶: 求值器 只有 32 位 视野 —— `~` 只 认 U 后缀, 关系比较 的 无符号分支 一律 32 位 ⟹
        `#if ~0ULL > 0` 判假 (C: ULLONG_MAX > 0 真), `#if ~0ULL < 0` 判真 (C: 无符号比较 假).
   修法: 新增 整型类() 按 C11 6.4.4.1 后缀 (U/L/LL 的组合) 判 字面量 宽度 与 符号;
        `~` 与 关系比较 按 该 类型 走 (无符号 64 位 字面量 ⟹ 64 位 无符号 比较).
   本锚: 正反双向 (该真 的 真 / 该假 的 假) + 运行时 打印 对照. */
// @EXPECTED out:out=15
// @EXPECTED exit:0
#include <stdio.h>

#if ~0ULL > 0
#define T1 1
#else
#define T1 0
#endif

#if ~0U > 0xffffU
#define T2 1
#else
#define T2 0
#endif

#if ~0ULL == 0xFFFFFFFFFFFFFFFFULL
#define T3 1
#else
#define T3 0
#endif

#if ~0LL < 0
#define T4 1
#else
#define T4 0
#endif

/* 反向断言: 以下 三条 在 C 里 为 假/真 —— 求值器 若 维持 旧 32 位 语义 就 会 反向 */
#if ~0ULL < 0
#error "~0ULL < 0 应 假 (无符号 64 位 比较)"
#endif
#if ~0U > 0xffffffffU
#error "~0U > 0xffffffffU 应 假 (32 位 无符号 上限相等)"
#endif
#if !(~0 < 0)
#error "~0 < 0 应 真 (int 提升: -1 < 0)"
#endif

int main(void) {
    printf("out=%d\n", T1 + T2 * 2 + T3 * 4 + T4 * 8);
    return 0;
}
