// @EXPECTED compile_fail
// @EXPECTED err:A6017
// @EXPECTED err:_Static_assert
#包含 <stdio.h>
#包含 <stdint.h>
/* 族5 #99 类型宽度显式化 负锚 (机制语义): int8_t 必须按 1 字节 显式定宽。
   `_Static_assert(sizeof(int8_t) == 2, ...)` 断言错误宽度 → 必须编译期拒绝 (A6017);
   若 int8_t 落 隐式 int/宽 2 字节, 或 静态断言 不校验宽度, 该负锚反转。
   正锚 feat_type_width.c 校验 sizeof int8_t == 1 与 算术宽度。 */
函数 整 主(空) {
    _Static_assert(sizeof(int8_t) == 2, "int8_t must be 1 byte");
    返 0;
}
