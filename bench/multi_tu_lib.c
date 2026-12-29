/* N5 ext bench: multi_tu_lib — multi_tu 的第二编译单元 */
long long mt_work(long long x, int k) {
    long long s = 0;
    int i;
    for (i = 0; i < 8; i++) {
        s += ((x + i) * (long long)(k + 1)) & 1023;
    }
    return s;
}
