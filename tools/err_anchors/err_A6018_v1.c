// @EXPECTED err:A6018
// @EXPECTED compile_fail
/* D2 distinct trigger form (if1) for A6018 (2026-12-19) */
# 包含 <stdio.h>
 
 
 
构 点 { 整 x; 双 y; 字 c; }

函数 整 主(空) {
若 (1) {

    整 off = 反射 字段偏移(点, 这个字段不存在);
    格式化 "off=%d\n", off;
    返 0;

    }
    返 0;
}
