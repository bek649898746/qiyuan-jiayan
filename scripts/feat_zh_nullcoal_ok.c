// @EXPECTED out:NC 7 99
// @EXPECTED exit:0
/* 族13 #266 正锚: 空合 x, a, b; — a 非 0 取 a, a 为 0 取 b (两分支都实跑). */
#include <stdio.h>
函数 整 主(空) {
    整 a = 7; 整 b = 99; 整 r = 0;
    空合 r, a, b;
    整 c = 0; 整 r2 = 0;
    空合 r2, c, b;
    格式化 "NC %d %d\n", r, r2;
    若 (r != 7 || r2 != 99) 返 1;
    返 0;
}
