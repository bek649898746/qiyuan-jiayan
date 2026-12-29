/* N5 ext bench: switch_str — 字符串首字符 switch + 小 switch 跳转（switch 形态覆盖） */
#include <stdio.h>

static int tok_id(const char *s) {
    int a = s[0] & 0xff;
    switch (a) {
    case 'a': return 1;
    case 'b': return 2;
    case 'c': return 3;
    case 'd': return 4;
    case 'e': return 5;
    case 'f': return 6;
    case 'g': return 7;
    case 'h': return 8;
    default: return 0;
    }
}

int main(void) {
    const char *w[6];
    int r;
    long long acc = 0;
    w[0] = "alpha";
    w[1] = "bravo";
    w[2] = "charlie";
    w[3] = "delta";
    w[4] = "echo";
    w[5] = "foxtrot";
    for (r = 0; r < 800000; r++) {
        int k = r % 6;
        acc += (long long)tok_id(w[k]) * (long long)(r & 7);
        switch (r & 3) {
        case 0: acc += 1; break;
        case 1: acc += 3; break;
        case 2: acc += 5; break;
        default: acc += 7; break;
        }
    }
    printf("SWITCH_STR %lld\n", acc);
    return 0;
}
