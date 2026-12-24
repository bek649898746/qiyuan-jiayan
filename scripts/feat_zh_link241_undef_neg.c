// @EXPECTED compile_fail
// @EXPECTED err:A6100
#包含 <stdio.h>
/* 族12 #241 链接模型完整 负锚: `extern int undef_fn(int);` 已声明 未定义 且 被调用 → A6100 未定义外部符号；
   单文件 不 静默 生成 缺符号 PE; 分模块 须 -c + 链接器 解析。 */
extern int undef_fn(int x);
函数 整 主(空) {
    格式化 "%d\n", undef_fn(1);
    返 0;
}
