/* 45: conversion to _Bool normalizes any non-zero scalar to 1 (C11 6.3.1.2), incl. float 0.5. */
#include <stdio.h>
int main(void) {
    _Bool a = 2, b = 0, c = 0.5, d = 0.0;
    printf("%d %d %d %d\n", a, b, c, d);
    a = 7;
    b = 1;
    c = 0.0;
    d = 3.7;
    printf("%d %d %d %d\n", a, b, c, d);
    return 0;
}
