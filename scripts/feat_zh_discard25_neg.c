// @EXPECTED compile_fail
// @EXPECTED err:A3101
#包含 <stdio.h>
/* 族1 #25 显式丢弃 负锚 (家族1 深度补 · 2026-12-19): `丢弃 x;` 后 读取 x 必须 A3101 (移动后源失效);
   证明 显式丢弃 真把 x 标为 已移 (不是 no-op)。 */
函数 整 主(空) {
    整 x = 5;
    丢弃 x;
    整 y = x;
    格式化 "NEVER %d\n", y;
    返 0;
}
