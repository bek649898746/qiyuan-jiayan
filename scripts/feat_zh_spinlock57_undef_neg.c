// @EXPECTED compile_fail
// @EXPECTED err:A1001
// @EXPECTED err:锁住:
// @EXPECTED err:互斥锁
// @EXPECTED err:__mtx_
#包含 <stdio.h>
/* 族3 #57 自旋锁 负锚: `锁住 未声明锁 { … }` 既非已声明 互斥锁 也非已声明变量 → A1001；
   原 静默生成 无锁 临界区 (临界区无互斥保护)；修复后响亮拒绝 (共享路径 语句层 锁住 校验)。 */
函数 整 主(空) {
    锁住 未声明锁 { 格式化 "NEVER\n", 0; }
    返 0;
}
