// @EXPECTED exit:0
// @EXPECTED silent:0
/* 裸 char 语义守卫（2026-12-20 G2.1 生成式：方向随 @SEM 真源翻转，不是手改化石）。
 * 真源：主源 srclib_jiayan/qcc_zh.jy 的 `@SEM char_signedness = signed`
 *   （C11 6.2.5p15 实现定义；x86 gcc 惯例；12-15 刀2344 round2 迁移；锚 41 与 gcc -O0 一致）。
 * 史：原为 09-25 无符号守卫（阻断过两次 unsigned→signed）；12-20 定案 signed，改由生成器接续。
 * ⚠️ 闸 `run_tests_zh.py` L1699 只读文件前 600 字节解析 @EXPECTED ⟹ `// @EXPECTED` 须留在第一行。
 */
// 回归: union 成员重叠 (2026-08-09 语言特性覆盖)
union U { int i; char c[4]; };
union U gu;
int main(void) {
    union U u;
    u.i = 0x12345678;
    if (u.c[0] != 0x78) return 1;
    if (u.c[1] != 0x56) return 2;
    if (u.c[3] != 0x12) return 3;
    gu.i = 0xAABBCCDD;
    // GEN:SEM:char_signedness:BEGIN
    if ((unsigned char)gu.c[0] != 0xDD) return 4;
    if (gu.c[0] >= 0) return 6; /* 裸 char 必须读成 -35：@SEM char_signedness = signed */
    // GEN:SEM:char_signedness:END
    if ((unsigned char)gu.c[2] != 0xBB) return 5;
    return 0;
}
