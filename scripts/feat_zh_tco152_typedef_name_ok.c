// @EXPECTED out:TDEF 1
// @EXPECTED exit:0
#包含 <stdio.h>
/* 族7 #152 尾调用优化 回归正锚: `尾调用优化` 作 typedef 别名 / 变量声明 (非 marker) 必须 正常 编译运行;
   顶层 TCO 守卫 只 拒 marker 形 `尾调用优化;` (next == 分号) —— 原 过宽守卫 把 `尾调用优化 x;` 误判 A6115. */
typedef int 尾调用优化;
尾调用优化 x;
int main(void) { x = 1; printf("TDEF %d\n", x); return x - 1; }
