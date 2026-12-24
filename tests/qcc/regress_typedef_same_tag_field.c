// @EXPECTED exit:0
// @EXPECTED out:PASS
#include <stdio.h>
/* R4-D (A6117): typedef 名 与 struct tag 同名 时，字段类型 取 typedef（C11 6.2.3 命名空间分离） */
typedef enum { R4TS_A = 1, R4TS_B = 2 } r4_tag_state;
struct r4_tag_state { r4_tag_state tunnel_state; };
int main(void) {
    struct r4_tag_state s;
    s.tunnel_state = R4TS_A;
    if ((int)s.tunnel_state != 1) return 1;
    printf("PASS\n");
    return 0;
}
