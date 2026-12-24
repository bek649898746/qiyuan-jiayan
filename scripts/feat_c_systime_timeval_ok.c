/* feat_c_systime_timeval_ok.c — 反向包含顺序：<sys/time.h> 先、<winsock2.h> 后（刀2046）
   与 feat_c_winsock2_timeval_ok.c 成对：两个内建头共享 `_QCC_TIMEVAL_DEFINED` ⟹ 无论谁先，
   `struct timeval` / `struct timezone` 只定义一次，sizeof 恒 8/8（本编译器对同形二次定义
   是**追加字段**，不是去重 ⟹ 守卫漏一处就 ABI 翻倍到 16/16）。 */
// @EXPECTED out:TV 8 8 3 4
// @EXPECTED exit:0
#include <sys/time.h>
#include <winsock2.h>
#include <stdio.h>

int main(void)
{
    struct timeval tv;
    struct timezone tz;
    tv.tv_sec = 3;
    tv.tv_usec = 4;
    tz.tz_minuteswest = 0;
    tz.tz_dsttime = 0;
    printf("TV %d %d %ld %ld\n", (int)sizeof(struct timeval), (int)sizeof(struct timezone),
           (long)tv.tv_sec, (long)tv.tv_usec);
    return (int)(tz.tz_minuteswest + tz.tz_dsttime);
}
