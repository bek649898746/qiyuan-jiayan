// @EXPECTED compile_fail
// @EXPECTED err:A6116
#包含 <stdio.h>
/* 族15 #287 条件编译深化 负锚: `#if` 未闭合 (缺 #endif).
   修复前: 条件栈 残留 静默 接受 (rc=0); 修复后 词法 收尾 A6116. */
#if 1
函数 整 主(空) { 格式化 "A\n"; 返 0; }
