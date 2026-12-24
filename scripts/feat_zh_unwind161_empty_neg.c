// @EXPECTED compile_fail
// @EXPECTED err:A6053
#包含 <stdio.h>
/* 族7 #161 栈展开 unwinding 负锚 (定案 S-21: 清理语义 由 延迟/无论如何 承担):
   空 `延迟;` → A6053 需要一条语句; 防止 注册 空延迟项 伪装 清理。 */
函数 整 主(空) {
    延迟;
    格式化 "NEVER\n", 0;
    返 0;
}
