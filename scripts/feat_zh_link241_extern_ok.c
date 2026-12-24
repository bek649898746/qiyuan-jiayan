// @EXPECTED out:LINK241 7
// @EXPECTED exit:0
#包含 <stdio.h>
/* 族12 #241 链接模型完整 正锚（单编译单元 外部链接面）: `extern int g_ext;` 声明 + 同单元定义,
   语义等同 跨 .o 全局符号 由 链接器 解析; 运行 读 7。跨 .o/-c+jyld 由 scripts/check_jyld_link_smoke.py 覆盖。 */
extern int g_ext;
int g_ext = 7;
函数 整 主(空) {
    格式化 "LINK241 %d\n", g_ext;
    返 (g_ext == 7) ? 0 : 1;
}
