/* N5 ext bench: mem_ops — memset/memcpy/strlen 循环（运行库内存操作覆盖） */
#include <stdio.h>
#include <string.h>

int main(void) {
    char buf[256];
    char buf2[256];
    long long s = 0;
    int r;
    for (r = 0; r < 120000; r++) {
        memset(buf, 'A' + (r % 26), 255);
        buf[255] = 0;
        memcpy(buf2, buf, 256);
        s += (long long)strlen(buf2);
        s += (long long)buf2[r & 255];
    }
    printf("MEM_OPS %lld\n", s);
    return 0;
}
