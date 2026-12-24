/* feat_c_winsock2_timeval_ok.c — 内建 <winsock2.h> / <sys/time.h> 的 timeval 守卫（刀2045/2046）
   病灶链：
   ① 刀2045 前：<winsock2.h> 完全没有 `struct timeval` ⟹ openssl `internal/time.h` 的
      `static ossl_inline … ossl_time_to_timeval` 里 `struct timeval tv;` 的 `tv` 未登记 ⟹ `A1001 'tv'`。
   ② 刀2045 只补了 <winsock2.h>，而 <sys/time.h> 也定义同一组结构、**两个守卫不共享** ⟹
      同时包含两头时本编译器把「同形 struct 二次定义」**追加字段** ⟹ `sizeof(struct timeval)`
      8→16、`sizeof(struct timezone)` 8→16（ABI 静默翻倍；skeptic 实测 EFFD15C0 = 16/16）。
   修法：两处都包 `_QCC_TIMEVAL_DEFINED`（谁先到谁定义）。本锚 = **winsock2 先、sys/time 后**
   + sizeof==8 断言（翻倍即红）。
   （另一顺序见 feat_c_systime_timeval_ok.c） */
// @EXPECTED out:TV 8 8 1 2
// @EXPECTED exit:0
#include <winsock2.h>
#include <sys/time.h>
#include <stdio.h>

int main(void)
{
    struct timeval tv;
    struct timezone tz;
    tv.tv_sec = 1;
    tv.tv_usec = 2;
    tz.tz_minuteswest = 0;
    tz.tz_dsttime = 0;
    printf("TV %d %d %ld %ld\n", (int)sizeof(struct timeval), (int)sizeof(struct timezone),
           (long)tv.tv_sec, (long)tv.tv_usec);
    return (int)(tz.tz_minuteswest + tz.tz_dsttime);
}
