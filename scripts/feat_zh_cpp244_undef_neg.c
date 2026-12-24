// @EXPECTED compile_fail
// @EXPECTED err:A6100
// @EXPECTED err:外部符号 'cf'
#包含 <stdio.h>
/* 族12 #244 C++ 互操作 负锚 (机制语义): `extern "C++" int cf(int);` 的 链接规格 声明
   经共享路径 消费后 按 C ABI 登记为 外部符号; 单文件调用 缺定义 → 链接模型 必须 报 A6100
   未定义的外部符号 'cf' (防 声明 被静默丢弃 / 未绑定 C++ 符号 静默 call)。
   正锚 feat_zh_cpp244_decl_ok.c: 同 编译单元 给 C ABI 定义 并 运行。 */
extern "C++" int cf(int x);
函数 整 主(空) {
    格式化 "%d\n", cf(1);
    返 0;
}
