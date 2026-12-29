// @EXPECTED err:A5002
/* D2 distinct trigger form (if1) for A5002 (2026-12-19) */
#包含 <stdio.h>

 

int main(void) {
若 (1) {

    int x = 42;
    int *restrict a = &x;
    int *restrict b = &x;    
    if (*a != 42) return 1;
    if (*b != 42) return 2;
    return 0;

    }
    返 0;
}
