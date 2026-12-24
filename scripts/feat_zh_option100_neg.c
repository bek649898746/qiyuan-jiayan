// @EXPECTED compile_fail
// @EXPECTED err:A8001
#包含 <stdio.h>
/* 族5 #100 Option/Result 类型 负锚 (家族5 深度补 · 2026-12-19): `可空 整 x = 空;` 未解包就 `x + 1` 必须 A8001;
   证明 可空类型 取值 前 必须 解包/判空窄化 (不是静默当普通整数)。 */
函数 整 主(空) {
    可空 整 x;
    x = 空;
    整 y = x + 1;
    格式化 "NEVER %d\n", y;
    返 0;
}
