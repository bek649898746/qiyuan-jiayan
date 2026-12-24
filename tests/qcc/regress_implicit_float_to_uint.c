// @EXPECTED exit:0
// @EXPECTED out:PASS
#include <stdio.h>
/* R4-D4b: implicit double -> integer (u64/u32/s64) conversions through all shared paths:
   declaration init (local/global/static), assignment, ternary, comma, array/struct init,
   array element / member / deref store, function return, function argument. */
typedef struct { unsigned int u; unsigned long long w; } S;
unsigned long long gb = 1e18;
unsigned int gu = 4e9;
static unsigned long long sg = 1e18;
static unsigned int su = 4e9;

static unsigned long long ret_u64(void) { return 1e18; }
static unsigned long long ret_u64v(double d) { return d; }
static unsigned int ret_u32(void) { return 4e9; }
static long long ret_s64(void) { return 1e18; }
static int take_u64(unsigned long long x) { return x == 1000000000000000000ULL; }
static int take_u32(unsigned int x) { return x == 4000000000u; }

int main(void) {
    unsigned int a = 4e9;
    unsigned long long b = 1e18;
    long long s = (long long)1e18;
    static unsigned long long sb = 1e18;
    static unsigned int sa = 4e9;
    S st = { 4e9, 1e18 };
    unsigned long long wa[2] = { 1e18, 2e18 };
    unsigned int arr[2];
    unsigned long long warr[2];
    S s2;
    unsigned int lu;
    unsigned long long lw;
    unsigned int *pu;
    unsigned long long *pw;
    int ok = 1;
    arr[0] = 4e9;
    warr[0] = 1e18;
    s2.u = 4e9;
    s2.w = 1e18;
    pu = &lu;
    pw = &lw;
    *pu = 4e9;
    *pw = 1e18;
    if (!(a == 4000000000u)) { printf("FAIL decl u32\n"); ok = 0; }
    if (!(b == 1000000000000000000ULL)) { printf("FAIL decl u64\n"); ok = 0; }
    if (!(s == 1000000000000000000LL)) { printf("FAIL decl s64\n"); ok = 0; }
    if (!(gb == 1000000000000000000ULL)) { printf("FAIL global u64\n"); ok = 0; }
    if (!(gu == 4000000000u)) { printf("FAIL global u32\n"); ok = 0; }
    if (!(sg == 1000000000000000000ULL)) { printf("FAIL static global u64\n"); ok = 0; }
    if (!(su == 4000000000u)) { printf("FAIL static global u32\n"); ok = 0; }
    if (!(sb == 1000000000000000000ULL)) { printf("FAIL static local u64\n"); ok = 0; }
    if (!(sa == 4000000000u)) { printf("FAIL static local u32\n"); ok = 0; }
    if (!(st.u == 4000000000u) || !(st.w == 1000000000000000000ULL)) { printf("FAIL struct init\n"); ok = 0; }
    if (!(wa[0] == 1000000000000000000ULL) || !(wa[1] == 2000000000000000000ULL)) { printf("FAIL array init\n"); ok = 0; }
    if (!(arr[0] == 4000000000u) || !(warr[0] == 1000000000000000000ULL)) { printf("FAIL elem store\n"); ok = 0; }
    if (!(s2.u == 4000000000u) || !(s2.w == 1000000000000000000ULL)) { printf("FAIL member store\n"); ok = 0; }
    if (!(lu == 4000000000u) || !(lw == 1000000000000000000ULL)) { printf("FAIL deref store\n"); ok = 0; }
    if (!(ret_u64() == 1000000000000000000ULL)) { printf("FAIL ret u64\n"); ok = 0; }
    if (!(ret_u64v(1e18) == 1000000000000000000ULL)) { printf("FAIL ret u64v\n"); ok = 0; }
    if (!(ret_u32() == 4000000000u)) { printf("FAIL ret u32\n"); ok = 0; }
    if (!(ret_s64() == 1000000000000000000LL)) { printf("FAIL ret s64\n"); ok = 0; }
    if (!take_u64(1e18) || !take_u32(4e9)) { printf("FAIL arg\n"); ok = 0; }
    b = 1e18; a = 4e9;
    if (!(b == 1000000000000000000ULL) || !(a == 4000000000u)) { printf("FAIL assign\n"); ok = 0; }
    b = (1 ? 1e18 : 2e18);
    if (!(b == 1000000000000000000ULL)) { printf("FAIL ternary\n"); ok = 0; }
    b = (a, 1e18);
    if (!(b == 1000000000000000000ULL)) { printf("FAIL comma\n"); ok = 0; }
    if (!ok) return 1;
    printf("PASS\n");
    return 0;
}
