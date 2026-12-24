// @EXPECTED out:HOOKINSTALL OK
// @EXPECTED exit:0
#包含 <stdio.h>
/* 族7 #162 恐慌捕获/处理钩子 正锚（无恐慌 安装路径）: `恐慌钩子 = 钩;` 注册合法并正常退出；
   钩子实际 调用 由 兄弟锚 feat_zh_panic_hook_eq_ok.c / feat_zh_panic_hook_ok.c (恐慌→先调钩子→exit 1) 验证。 */
空 钩(空) { 格式化 "H", 0; }
函数 整 主(空) {
    恐慌钩子 = 钩;
    格式化 "HOOKINSTALL OK\n", 0;
    返 0;
}
