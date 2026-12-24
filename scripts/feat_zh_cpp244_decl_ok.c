// @EXPECTED out:CPP244 11
// @EXPECTED exit:0
#包含 <stdio.h>
/* 族12 #244 C++ 互操作 正锚 (机制语义): `extern "C++" int cf(int);` 链接规格声明 被 解析登记,
   同编译单元 给出 C ABI 定义 并 直接调用 (无 C++ name mangling 依赖) → 输出 CPP244 11。 */
extern "C++" int cf(int x);
整 cf(整 x) { 返 x + 10; }
函数 整 主(空) {
    格式化 "CPP244 %d\n", cf(1);
    返 0;
}
