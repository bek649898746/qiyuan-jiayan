// @EXPECTED exit:0
// @EXPECTED out:PASS
#include <stdio.h>
#include <stdint.h>
/* R4-D4/R1: 无符号↔浮点 转换 — u32→f64 / u64→f64 / f64→u32 / f64→u64（含 typedef unsigned） */
int main(void) {
    unsigned int u = 4000000000u;
    unsigned long long w = 15000000000000000000ULL;
    uint32_t u32 = 3500000000u;
    uint64_t u64 = 13000000000000000000ULL;
    double a = (double)u;
    double b = (double)w;
    double c = (double)u32;
    double d = (double)u64;
    unsigned int x = (unsigned int)4e9;
    unsigned long long y = (unsigned long long)1e18;
    unsigned int z = (unsigned int)3.5e9;
    unsigned long long t = (unsigned long long)1.5e19;
    int ok = (a == 4000000000.0) && (b > 1.4e19) && (b < 1.6e19) && (c == 3500000000.0)
          && (d > 1.2e19) && (d < 1.4e19)
          && (x == 4000000000u) && (y == 1000000000000000000ULL)
          && (z == 3500000000u) && (t > 14000000000000000000ULL);
    if (!ok) {
        printf("FAIL a=%.1f b=%.1f c=%.1f d=%.1f x=%u y=%llu z=%u t=%llu\n",
               a, b, c, d, x, y, z, t);
        return 1;
    }
    printf("PASS\n");
    return 0;
}
