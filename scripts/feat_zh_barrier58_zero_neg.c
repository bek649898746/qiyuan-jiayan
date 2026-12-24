// @EXPECTED compile_fail
// @EXPECTED err:A9007
#包含 <stdio.h>
/* 族3 #58 屏障 barrier 负锚 (家族3 深度补 · 2026-12-19): `栅栏 b, 0;` 参与者数 0 (必须 ≥1)。
   修复前: 静默 接受 0 参与者; 修复后 A9007。 */
函数 整 主(空) {
    栅栏 b, 0;
    汇合 b;
    格式化 "NEVER\n", 0;
    返 0;
}
