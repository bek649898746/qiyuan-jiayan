/* N5 ext bench: float_dot — double 点积（浮点覆盖；输出整数化 checksum，无浮点格式化） */
#include <stdio.h>

int main(void) {
    double a[64];
    double b[64];
    int i, r;
    long long chk = 0;
    for (i = 0; i < 64; i++) {
        a[i] = (double)(i % 17) * 0.5 + 1.0;
        b[i] = (double)(i % 13) * 0.25 + 0.75;
    }
    for (r = 0; r < 16000; r++) {
        double s = 0.0;
        for (i = 0; i < 64; i++) {
            s += a[i] * b[i];
        }
        chk += (long long)(s * 1000.0);
        a[r & 63] += 0.001;
    }
    printf("FLOAT_DOT %lld\n", chk);
    return 0;
}
