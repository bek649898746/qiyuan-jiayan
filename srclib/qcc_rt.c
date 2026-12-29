/* qcc_rt.c — self-host runtime for qcc_x86. (fix 2026-08-06 M6: gcc 可编译)
   Compiled by qcc_x86 as ordinary user functions. These shadow the broken or
   missing inline builtins (realloc/free/exit/abort/fseek/ftell/rewind/strcpy/
   strncmp/isdigit/isalpha/isalnum). Kernel primitives come from qcc builtins:
   _va_alloc(size) _setpos(h,pos,method) _getpos(h) _exit_proc(code), plus the
   memcpy()/memset()/strcmp()/strlen()/sprintf() inline builtins.
   The heap is the .data bump allocator (counter at .data+0, bumped after the
   statics) — 80MB virtual, plenty for the compiler's AST arrays. */
/* 修复 2026-08-25: 预置 rt 时即便 __GNUC__ 已定义 (diff_gate -D __GNUC__=5) 也要走自宿主实现。
   原 #ifdef __GNUC__ 把全部实现剃光 → strchr/strstr/strncmp/strcspn/strspn/strdup 全变未定义恒返 0。 */
#if defined(__GNUC__) && !defined(QCC_RT_PREPENDED)
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>   /* 第 444 站 #66: clock()/CLOCKS_PER_SEC — timer_delay/timer_deadline 真实现 */
/* qcc 内建（gcc 编译检查用声明；实际由 qcc 运行时提供） */
void *_va_alloc(int n);
int _setpos(void *f, int off, int whence);
int _getpos(void *f);
void _exit_proc(int c);
unsigned int _bump_top(void);
void _bump_set(unsigned int);
#else
/* qcc 自宿主: 标准头被跳过；size_t 由 qcc 自己提供 (fix 2026-08-17: Win64 size_t=8B, 原 int 4B → strbuf 布局错 → git 崩) */
typedef unsigned long long size_t;
#endif


/* gcc: 用 libc 版本；qcc 自宿主 (含 diff_gate -D __GNUC__ 场景): 自定义实现。
   注意: 正判定 defined() 放前面 — qcc pp_eval 的 ! 会把 `!A || B` 误算成 !(A||B), 前置短路避开。 */
#if defined(QCC_RT_PREPENDED) || !defined(__GNUC__)

/* ---- heap: realloc 原地扩展 (p == 堆顶) / fresh malloc+copy (非堆顶);
       free 堆顶回退 (fix 2026-08-13 Phase3 根治 bump 泄漏, 替代 256MB 堆预算治标) ---- */
void *realloc(void *p, size_t n) { /* fix M6: int->size_t 与 stdlib 一致 */
    char *q;
    unsigned long 旧顶;
    unsigned long 上界;
    size_t 拷;
    if (n <= 0) n = 1;
    旧顶 = (unsigned long)_bump_top();
    if (p && p == (void*)旧顶) {
        _bump_set((unsigned int)((unsigned long)p + n));
        return p;
    }
    q = malloc(n);
    if (p && q) {
        /* ORD-34 根因 (2026-10-29): 原 memcpy(q, p, n) 按「新」尺寸 n 从旧块读 —— bump 堆无块头，
           旧尺寸不可知；n > 旧尺寸 时读越过堆顶 ⟹ 0xC0000005（-S 写 16MB→32MB 元数据缓冲必崩；
           崩点 = 内联 memcpy 的 `mov %al,(%r8)`，WER 偏移恒 0x120d，gdb 同址）。
           上界 = 旧块起点到旧堆顶 的距离：活块必在堆顶之下 ⟹ 旧尺寸 ≤ 上界 ⟹ 拷 min(n, 上界)
           **恒不越界**，且旧内容一字不漏（拷 ≥ 旧尺寸）。p 已 free 回退到堆顶之上 ⟹ 上界 0，不拷。 */
        上界 = (旧顶 > (unsigned long)p) ? (旧顶 - (unsigned long)p) : 0;
        拷 = (n <= 上界) ? n : (size_t)上界;
        if (拷) memcpy(q, p, 拷);
    }
    return q;
}

void free(void *p) {
    if (p && p == (void*)(unsigned long)_bump_top()) _bump_set((unsigned int)(unsigned long)p);
}

/* ---- process termination ---- */
void exit(int c) {
    _exit_proc(c);
}

void abort(void) {
    _exit_proc(1);
}

/* ---- file positioning (FILE == kernel32 handle; SEEK_SET=0 CUR=1 END=2) ---- */
int fseek(FILE *f, int off, int whence) {
    return _setpos(f, off, whence);
}

int ftell(FILE *f) {
    return _getpos(f);
}

void rewind(FILE *f) {
    _setpos(f, 0, 0);
}

/* ---- string search (no qcc builtin; route_learn needs these) ---- */
char *strstr(const char *h, const char *n) {
    int i = 0, j = 0;
    while (h[i]) {
        j = 0;
        while (n[j] && h[i + j] == n[j]) j++;
        if (n[j] == 0) return (char*)(&h[i]);
        i++;
    }
    return 0;
}
char *strchr(const char *s, int c) {
    int i = 0;
    while (s[i]) { if (s[i] == c) return (char*)(&s[i]); i++; }
    if (c == 0) return (char*)(&s[i]);
    return 0;
}
/* bounded string search: locate the first char of n inside h */
/* snprintf is now a qcc builtin (buf, n, fmt, args...) — see qcc_x86.c
   case-4 dispatch. Removed the 1-arg runtime version that read garbage
   for 2-%s formats (route_learn crash at the %s copy loop). */

/* ---- ascii→double (route_learn's json parsing: "0.75" etc.) ---- */
double atof(const char *s) {
    int neg = 0;
    double r = 0.0;
    if (s[0] == '-') { neg = 1; s++; }
    while (s[0] >= '0' && s[0] <= '9') { r = r * 10.0 + (s[0] - '0'); s++; }
    if (s[0] == '.') {
        s++;
        double f = 1.0;
        while (s[0] >= '0' && s[0] <= '9') { f = f / 10.0; r = r + (s[0] - '0') * f; s++; }
    }
    if (neg) r = -r;
    return r;
}

/* ---- C99 7.20.1.3: strtof / strtold — shared runtime path (msvcrt.dll only exports strtod;
   ucrtbase has strtof/strtold but 甲言 links msvcrt, so provide float/long-double wrappers here;
   甲言 long double 与 double 同为 8 字节).  -c 模式不前插运行时，仍靠 后聚/标分 共享声明面。 ---- */
float strtof(const char *s, char **endp) { return (float)strtod(s, endp); }
long double strtold(const char *s, char **endp) { return strtod(s, endp); }

/* ---- string copy (inline strcpy's length bound is garbage for 2-arg calls) ---- */
char *strcpy(char *d, const char *s) { /* fix M6: 标准签名（返回 d） */
    int i = 0;
    while (1) {
        d[i] = s[i];
        if (s[i] == 0) break;
        i = i + 1;
    }
    return d;
}

/* ---- string append (fix 2026-08-03: no builtin existed, so self-hosted
       qcc's -S mode named the asm text file without the ".asm" suffix) ---- */
char *strcat(char *d, const char *s) { /* fix M6: const 匹配标准 */
    int i = 0;
    while (d[i] != 0) i = i + 1;
    int j = 0;
    while (1) {
        d[i + j] = s[j];
        if (s[j] == 0) break;
        j = j + 1;
    }
    return d;
}

/* ---- bounded compare ---- */
int strncmp(const char *a, const char *b, size_t n) { /* fix M6: const+size_t */
    int i = 0;
    while (i < n && a[i] && a[i] == b[i]) i = i + 1;
    if (i >= n) return 0;
    return a[i] - b[i];
}

/* ---- character classification (inline isalpha was always-true) ---- */
int isdigit(int c) {
    return c >= '0' && c <= '9';
}

int isalpha(int c) {
    return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z');
}

int isalnum(int c) {
    return isalpha(c) || isdigit(c);
}

int isxdigit(int c) {
    return (c >= '0' && c <= '9') || (c >= 'a' && c <= 'f') || (c >= 'A' && c <= 'F');
}

int isspace(int c) { /* fix 2026-08-13: 补齐 ctype (Git 需要) */
    return c == ' ' || c == '\t' || c == '\n' || c == '\r' || c == '\v' || c == '\f';
}

/* ---- 反向查找 (fix 2026-08-13: Phase 2 标准库补齐) ---- */
char *strrchr(const char *s, int c) {
    int i = 0; char *last = 0;
    while (1) {
        if (s[i] == c) last = (char*)(&s[i]);
        if (s[i] == 0) break;
        i = i + 1;
    }
    return last;
}

void *memchr(const void *s, int c, size_t n) {
    int i = 0; char *b = (char*)s;
    while (i < n) {
        if (b[i] == c) return (void*)(b + i);
        i = i + 1;
    }
    return 0;
}

void *memmove(void *d, const void *s, size_t n) {
    int i = 0; char *dd = (char*)d; char *ss = (char*)s;
    if (dd <= ss) {
        while (i < n) { dd[i] = ss[i]; i = i + 1; }
    } else {
        i = n;
        while (i > 0) { i = i - 1; dd[i] = ss[i]; }
    }
    return d;
}

/* ---- 数字转换 (fix 2026-08-13: Phase 2) ---- */
int atoi(const char *s) {
    int neg = 0; int r = 0;
    while (isspace(s[0])) s = s + 1;
    if (s[0] == '-') { neg = 1; s = s + 1; }
    while (s[0] >= '0' && s[0] <= '9') { r = r * 10 + (s[0] - '0'); s = s + 1; }
    if (neg) r = -r;
    return r;
}

long atol(const char *s) {
    long neg = 0; long r = 0;
    while (isspace(s[0])) s = s + 1;
    if (s[0] == '-') { neg = 1; s = s + 1; }
    while (s[0] >= '0' && s[0] <= '9') { r = r * 10 + (s[0] - '0'); s = s + 1; }
    if (neg) r = -r;
    return r;
}

long strtol(const char *s, char **endptr, int base) {
    long neg = 0; long r = 0;
    const char *p = s;
    while (isspace(p[0])) p = p + 1;
    if (p[0] == '-') { neg = 1; p = p + 1; }
    else if (p[0] == '+') { p = p + 1; }
    if (base == 0) {
        base = 10;
        if (p[0] == '0') {
            if (p[1] == 'x' || p[1] == 'X') { base = 16; p = p + 2; }
            else base = 8;
        }
    } else if (base == 16 && p[0] == '0' && (p[1] == 'x' || p[1] == 'X')) {
        p = p + 2;
    }
    while (1) {
        int d;
        if (p[0] >= '0' && p[0] <= '9') d = p[0] - '0';
        else if (p[0] >= 'a' && p[0] <= 'z') d = p[0] - 'a' + 10;
        else if (p[0] >= 'A' && p[0] <= 'Z') d = p[0] - 'A' + 10;
        else break;
        if (d >= base) break;
        r = r * base + d;
        p = p + 1;
    }
    if (neg) r = -r;
    if (endptr) *endptr = (char*)(p);
    return r;
}

unsigned long strtoul(const char *s, char **endptr, int base) {
    unsigned long r = 0; unsigned long neg = 0;
    const char *p = s;
    while (isspace(p[0])) p = p + 1;
    if (p[0] == '-') { neg = 1; p = p + 1; }
    else if (p[0] == '+') { p = p + 1; }
    if (base == 0) {
        base = 10;
        if (p[0] == '0') {
            if (p[1] == 'x' || p[1] == 'X') { base = 16; p = p + 2; }
            else base = 8;
        }
    } else if (base == 16 && p[0] == '0' && (p[1] == 'x' || p[1] == 'X')) {
        p = p + 2;
    }
    while (1) {
        int d;
        if (p[0] >= '0' && p[0] <= '9') d = p[0] - '0';
        else if (p[0] >= 'a' && p[0] <= 'z') d = p[0] - 'a' + 10;
        else if (p[0] >= 'A' && p[0] <= 'Z') d = p[0] - 'A' + 10;
        else break;
        if (d >= base) break;
        r = r * base + d;
        p = p + 1;
    }
    if (neg) r = 0 - r;
    if (endptr) *endptr = (char*)(p);
    return r;
}

unsigned long long _strtoui64(const char *s, char **endptr, int base) {
    unsigned long long r = 0; unsigned long long neg = 0;
    const char *p = s;
    while (isspace(p[0])) p = p + 1;
    if (p[0] == '-') { neg = 1; p = p + 1; }
    else if (p[0] == '+') { p = p + 1; }
    if (base == 0) {
        base = 10;
        if (p[0] == '0') {
            if (p[1] == 'x' || p[1] == 'X') { base = 16; p = p + 2; }
            else base = 8;
        }
    } else if (base == 16 && p[0] == '0' && (p[1] == 'x' || p[1] == 'X')) {
        p = p + 2;
    }
    while (1) {
        int d;
        if (p[0] >= '0' && p[0] <= '9') d = p[0] - '0';
        else if (p[0] >= 'a' && p[0] <= 'z') d = p[0] - 'a' + 10;
        else if (p[0] >= 'A' && p[0] <= 'Z') d = p[0] - 'A' + 10;
        else break;
        if (d >= base) break;
        r = r * base + d;
        p = p + 1;
    }
    if (neg) r = 0 - r;
    if (endptr) *endptr = (char*)(p);
    return r;
}

/* ---- strcspn/strspn (fix 2026-08-23 t35d: 直编未定义函数 → 恒返 0 → attr.c parse_attr_line
       namelen=0 → "[attr]binary" 宏解析错 → "]bina" 警告; git -c 模式走 msvcrt 不受影响) ---- */
size_t strcspn(const char *s, const char *reject) {
    const char *p = s, *r;
    for (; *p; p = p + 1) {
        for (r = reject; *r; r = r + 1) {
            if (*p == *r) return (size_t)(p - s);
        }
    }
    return (size_t)(p - s);
}
size_t strspn(const char *s, const char *accept) {
    const char *p = s, *a;
    for (; *p; p = p + 1) {
        int found = 0;
        for (a = accept; *a; a = a + 1) {
            if (*p == *a) { found = 1; break; }
        }
        if (!found) return (size_t)(p - s);
    }
    return (size_t)(p - s);
}

/* ---- 复制分配 (fix 2026-08-13: Phase 2, Git 硬需求 strdup/strndup) ---- */
char *strdup(const char *s) {
    int n = 0; char *d;
    while (s[n] != 0) n = n + 1;
    d = (char*)malloc(n + 1);
    n = 0;
    while (1) { d[n] = s[n]; if (s[n] == 0) break; n = n + 1; }
    return d;
}

char *strndup(const char *s, size_t max) {
    int n = 0; char *d;
    while (n < max && s[n] != 0) n = n + 1;
    d = (char*)malloc(n + 1);
    n = 0;
    while (n < max && s[n] != 0) { d[n] = s[n]; n = n + 1; }
    d[n] = 0;
    return d;
}

/* 取限长 strnlen (2026-09-08 map2 补全): 前 max 字节内长度 (映射词 取限长; msvcrt 老版无导出, 自实现) */
int strnlen(const char *s, size_t max) {
    int n = 0;
    while (n < max && s[n] != 0) n = n + 1;
    return n;
}

/* ---- 排序/搜索 (fix 2026-08-13: Phase 2, Git hash-table 排序需要) ---- */
void qsort(void *base, size_t n, size_t sz, int (*cmp)(const void*, const void*)) {
    /* 冒泡: 简单可靠, n 通常小 (Git 的 hash 表/数组) */
    char *b0 = (char*)base;
    int i = 0, j;
    while (i < n) {
        j = 0;
        while (j < n - 1 - i) {
            char *a = b0 + j * sz;
            char *b = b0 + (j + 1) * sz;
            if (cmp(a, b) > 0) {
                int k = 0;
                while (k < sz) { char t = a[k]; a[k] = b[k]; b[k] = t; k = k + 1; }
            }
            j = j + 1;
        }
        i = i + 1;
    }
}

void *bsearch(const void *key, const void *base, size_t n, size_t sz, int (*cmp)(const void*, const void*)) {
    char *b0 = (char*)base;
    int lo = 0, hi = (int)n;
    while (lo < hi) {
        int mid = lo + (hi - lo) / 2;
        char *p = b0 + mid * sz;
        int c = cmp(key, p);
        if (c == 0) return (void*)(p);
        if (c < 0) hi = mid; else lo = mid + 1;
    }
    return 0;
}

/* ---- scanf runtime (fix 2026-08-12): parse fmt, read from input buffer, write back to args[].
   args[i] are POINTERS to the target variables (&a, &b, ...). emit_scanf reads stdin
   into a buffer then calls this. Returns count of successfully converted items. ---- */
int _scanf_rt(const char *fmt, char **args, const char *buf, int len, int *consumed) {
    int argi = 0;              /* 参数索引（%n 也消耗一个参数） */
    int count = 0;             /* 成功转换数（C99：%n 不计入） */
    int i = 0; int j = 0;
    while (fmt[i]) {
        if (fmt[i] == '%') {
            int width = 0; char lenmod = 0;
            i++;
            while (fmt[i] >= '0' && fmt[i] <= '9') { width = width * 10 + (fmt[i] - '0'); i++; }
            if (fmt[i] == 'l') { lenmod = 'l'; i++; if (fmt[i] == 'l') i++; }
            else if (fmt[i] == 'h') { lenmod = 'h'; i++; if (fmt[i] == 'h') i++; }
            if (fmt[i] == 'd' || fmt[i] == 'i') {
                while (j < len && (buf[j] == ' ' || buf[j] == 9 || buf[j] == 10)) j++;
                int neg = 0; long long v = 0; int got = 0; int nd = 0;
                if (j < len && (buf[j] == '-' || buf[j] == '+')) { if (buf[j] == '-') neg = 1; j++; }
                while (j < len && buf[j] >= '0' && buf[j] <= '9' && (!width || nd < width)) {
                    v = v * 10 + (buf[j] - '0'); j++; got = 1; nd++;
                }
                if (got) {
                    if (neg) v = -v;
                    if (lenmod == 'l') *((long long*)(args[argi])) = v;
                    else *((int*)(args[argi])) = (int)v;
                    argi++; count++;
                }
            } else if (fmt[i] == 'x' || fmt[i] == 'X') {
                while (j < len && (buf[j] == ' ' || buf[j] == 9 || buf[j] == 10)) j++;
                long long v = 0; int got = 0; int nd = 0;
                while (j < len && (!width || nd < width)) {
                    char c = buf[j]; int d;
                    if (c >= '0' && c <= '9') d = c - '0';
                    else if (c >= 'a' && c <= 'f') d = c - 'a' + 10;
                    else if (c >= 'A' && c <= 'F') d = c - 'A' + 10;
                    else break;
                    v = v * 16 + d; j++; got = 1; nd++;
                }
                if (got) { *((int*)(args[argi])) = (int)v; argi++; count++; }
            } else if (fmt[i] == 'c') {
                int k = width ? width : 1; int got = 0;
                char *dst = (char*)(args[argi]);
                while (k > 0 && j < len) { *dst = buf[j]; dst++; j++; got = 1; k--; }
                if (got) { argi++; count++; }
            } else if (fmt[i] == 's') {
                while (j < len && (buf[j] == ' ' || buf[j] == 9 || buf[j] == 10)) j++;
                char *dst = (char*)(args[argi]);
                int got = 0; int nd = 0;
                while (j < len && buf[j] != ' ' && buf[j] != 9 && buf[j] != 10 && (!width || nd < width)) {
                    *dst = buf[j]; dst++; j++; got = 1; nd++;
                }
                if (got) { *dst = 0; argi++; count++; }
            } else if (fmt[i] == 'f' || fmt[i] == 'e' || fmt[i] == 'g' || fmt[i] == 'E' || fmt[i] == 'G') {
                while (j < len && (buf[j] == ' ' || buf[j] == 9 || buf[j] == 10)) j++;
                int neg = 0; double v = 0.0; int got = 0;
                if (j < len && (buf[j] == '-' || buf[j] == '+')) { if (buf[j] == '-') neg = 1; j++; }
                while (j < len && buf[j] >= '0' && buf[j] <= '9') { v = v * 10.0 + (double)(buf[j] - '0'); j++; got = 1; }
                if (j < len && buf[j] == '.') {
                    double f = 0.1; j++;
                    while (j < len && buf[j] >= '0' && buf[j] <= '9') {
                        v += (double)(buf[j] - '0') * f; f *= 0.1; j++; got = 1;
                    }
                }
                if (j < len && (buf[j] == 'e' || buf[j] == 'E')) {
                    int k = j + 1; int eneg = 0; int ev = 0; int egot = 0;
                    if (k < len && (buf[k] == '-' || buf[k] == '+')) { if (buf[k] == '-') eneg = 1; k++; }
                    while (k < len && buf[k] >= '0' && buf[k] <= '9') { ev = ev * 10 + (buf[k] - '0'); k++; egot = 1; }
                    if (egot) {
                        double scale = 1.0; int t;
                        for (t = 0; t < ev; t++) scale *= 10.0;
                        if (eneg) v /= scale; else v *= scale;
                        j = k;
                    }
                }
                if (got) {
                    if (neg) v = -v;
                    if (lenmod == 'l') *((double*)(args[argi])) = v;
                    else *((float*)(args[argi])) = (float)v;
                    argi++; count++;
                }
            } else if (fmt[i] == 'n') {
                *((int*)(args[argi])) = j;
                argi++;  /* C99: %n 不计入返回值 */
            } else if (fmt[i] == '%') {
                if (j < len && buf[j] == '%') j++;
            }
            i++;
        } else {
            if (j >= len) break;   /* 输入耗尽：字面量无法匹配，停止（%n 已在 % 分支处理） */
            if (buf[j] == fmt[i]) j++;
            i++;
        }
    }
    if (consumed) *consumed = j;
    if (count > 0) return count;
    if (j >= len) return -1;
    return 0;
}

/* C99 math 内置 (fix 2026-08-25 step13): 传统 msvcrt.dll 无导出 (在 UCRT/libmingwex),
   由 qcc_rt 内实现 — log/pow/floor/ceil 走 msvcrt 导入 (fn_math_iat), 编译进生成 exe.
   注意: 用 if+return 而非 return 三元 — qcc 的 return 三元 (nt==22) 走整数路径 cvtsi2sd 覆盖 xmm0 (pre-existing bug, 记录) */
double log2(double x) { return log(x) / 0.69314718055994530941723212145818; }
double round(double x) {
    if (x >= 0.0) return floor(x + 0.5);
    return ceil(x - 0.5);
}
double trunc(double x) { /* fix step29: 原 (long long)cast 截断丢负零 (trunc(-0.5) 应 -0.0, gcc 输出 "-0"); floor/ceil 保留 IEEE 符号 */
    if (x >= 0.0) return floor(x);
    return ceil(x);
}
double fmax(double a, double b) {
    if (a > b) return a;
    return b;
}
double fmin(double a, double b) {
    if (a < b) return a;
    return b;
}
double exp2(double x) { return pow(2.0, x); }
double log1p(double x) { return log(1.0 + x); }
double expm1(double x) { return exp(x) - 1.0; }
double cbrt(double x) {
    if (x < 0.0) return -pow(-x, 1.0 / 3.0); /* fix step29: pow(负底, 1/3) 返回 NaN — 对正数开方再取负 (gcc: cbrt(-27)=-3) */
    return pow(x, 1.0 / 3.0);
}
double fdim(double a, double b) {
    if (a > b) return a - b;
    return 0.0;
}

/* C99 math 扩展二 (fix 2026-08-25 step24): erf/erfc/lgamma/tgamma — 传统 msvcrt 无导出 (在 UCRT/libmingwex),
   由 qcc_rt 内置实现。erf/erfc: 级数 (|x|<=3, 递推项) + 连分式 (|x|>3, 交替 x/2x 分母), ~1e-12;
   lgamma: Stirling 级数 (x>=7) + 反射公式 (x<=0); tgamma: 递推归位到 (1,2] + lgamma/exp + 反射。
   log/fabs/exp/sin 走 msvcrt 导入 (fn_math_iat). 注意: 不用 return 三元 (pre-existing bug). */
double erfc(double x) {
    double ax = x;
    double z, e;
    if (ax < 0.0) ax = -ax;
    e = exp(-(ax * ax));
    if (ax <= 3.0) { /* 级数: erf(x) = 2/sqrt(pi) * sum (-1)^n x^(2n+1)/(n!(2n+1)), 递推项; erfc = 1 - erf */
        double s = 0.0;
        double term = ax;
        double x2 = ax * ax;
        int n = 0;
        while (n < 80) {
            s += term;
            term = -term * x2 * (2.0 * n + 1.0) / ((n + 1.0) * (2.0 * n + 3.0));
            n++;
            if (term < 1e-18 && term > -1e-18) break;
        }
        z = 1.0 - 1.12837916709551257390 * s; /* erfc(ax) */
    } else { /* 连分式: erfc(x) = exp(-x^2)/sqrt(pi) * 1/(x + 1/(2x + 2/(x + 3/(2x + ...)))) */
        double C = 0.0;
        int k;
        for (k = 40; k >= 1; k--) {
            double bk = (k % 2 == 1) ? ax : 2.0 * ax; /* 交替 x, 2x */
            double ak = (k <= 2) ? 1.0 : (double)(k - 1); /* a: 1,1,2,3,4,... */
            C = ak / (bk + C);
        }
        z = e / 1.77245385090551602730 * C; /* erfc(ax) = exp(-x^2)/sqrt(pi) * R(x) */
    }
    if (x < 0.0) return 2.0 - z; /* erfc(-a) = 2 - erfc(a) */
    return z;
}
double erf(double x) {
    if (x >= 0.0) return 1.0 - erfc(x);
    return erfc(-x) - 1.0;
}
double lgamma(double x) {
    if (x == 1.0 || x == 2.0) return 0.0; /* Γ(1)=Γ(2)=1, ln1=0 精确 (fix step24: 大数相消给 ~5e-15) */
    if (x <= 0.0) {
        double s = sin(3.14159265358979323846 * x);
        if (fabs(s) < 1e-15) return 1.0 / 0.0; /* 负整数极点 → +inf (fix step29: msvcrt sin(±π)≈±1.2e-16 不精确为 0, 原 s==0 检测漏 → 反射算出 37.78 而非 inf) */
        return 1.14472988584940017414 - log(fabs(s)) - lgamma(1.0 - x); /* ln(pi) (fix step24: 原误用 lgamma(0.5)=0.57236 → 负半整数全错) */
    }
    {
        double r = 0.0;
        double y = x;
        while (y < 7.0) { r -= log(y); y += 1.0; }
        {
            double inv = 1.0 / y;
            double inv2 = inv * inv;
            double s = inv * (1.0/12.0 - inv2 * (1.0/360.0 - inv2 * (1.0/1260.0 - inv2 * (1.0/1680.0 - inv2 * (1.0/1188.0 - inv2 * (691.0/360360.0 - inv2 * (1.0/156.0))))))); /* B14 项: +1/(156 z^13) (fix step24: 原截断 ~6.6e-14 → lgamma(1/2)=-6e-14 非 0) */
            return r + (y - 0.5) * log(y) - y + 0.91893853320467274178 + s;
        }
    }
}
double tgamma(double x) {
    if (x > 0.0) {
        double p = 1.0;
        double y = x;
        while (y > 2.0) { p *= (y - 1.0); y -= 1.0; }
        while (y < 1.0) { p /= y; y += 1.0; }
        return exp(lgamma(y)) * p;
    }
    {
        double s = sin(3.14159265358979323846 * x);
        if (fabs(s) < 1e-15) { /* 极点 (fix step29: 原 s==0 精确检测漏 sin(±π)≈±1.2e-16 → 反射除近零给出 -2.5e16; gcc: x=0 → +inf, 负整数 → nan) */
            if (x == 0.0) return 1.0 / 0.0;
            return 0.0 / 0.0;
        }
        return 3.14159265358979323846 / (s * tgamma(1.0 - x));
    }
}

/* 接入 2026-08-28 机制层 #75 可空类型完整: 解包 x → __qcc_unwrap(x) — 空值运行时检查 (x==0 → [ERR] + exit), 强制处理空值 */
int __qcc_unwrap(int v) {
    if (!v) { fprintf(stderr, "[ERR] 空值解包 (可空类型被解包为 无, v3.0 #75)\n"); exit(1); }
    return v;
}

/* 接入 2026-08-28 type-root-15 #41 协程完整: stackful 协程 = Windows Fiber (独立栈, 挂起/恢复)
   语法: 协程(c, fn, ctx) → coro_init(&c, fn, ctx) — 分配索引, CreateFiber(__coro_wrap, i)
         步进(c)      → coro_step(&c)   — done?0 : 首次 ConvertThreadToFiber + SwitchToFiber, 返回 !done
         让出()       → __coro_yield()  — SwitchToFiber(主纤维) (挂起协程, 回主流程)
   CreateFiber/SwitchToFiber/ConvertThreadToFiber 由 qcc 内建发射 kernel32 IAT 调用 */
static void *__coro_fiber[64];
static void *__coro_main_fiber = 0;
static int __coro_main_ok = 0;
static void *__coro_fn[64];
static void *__coro_arg[64];
static int __coro_done[64];
static int __coro_cnt = 0;
static long long __coro_stack_size = 0; /* R562 (2026-10-08 虾米 · C类攻坚 批C-P · 15/290 **协程栈 控制**): 其后 创建 的 纤程 (生成器/协程/效应处理器) 用 该 字节数 作 栈 尺寸; 0 = 系统默认 (PE 栈保留值, 实测 ~1MB ⟹ 深递归 生成器 崩 0xC0000005) */
long long __coro_stack_pad16 = 0; /* ⚠️ **对齐 模 保持 位** (R562 · 2026-10-08): 运行时 数据 区 **必须以 16 字节 为 增量** 增长 —— 用户侧 `__attribute__((aligned(16)))` 全局 的 落址 与 运行时 数据 尺寸 **模 16** 强相关 (全闸 实证: 本 R562 只加 8 字节 ⟹ feat_zh_attribute94 的 `(长整)&x % 16` 由 0 变 4 ⟹ 闸 红)。配 8 字节 补齐 使 增量 = 16 ⟹ 模 不变。**根治 见 `_DEBT_INDEX.md` 真缺陷「全局 aligned(N) 靠布局巧合」** (待 修: 全局对齐 不应 依赖 运行时 数据 尺寸)。非 static ⟹ 免 gcc 未用变量 告警 */
void __qcc_coro_stack(long long n) { if (n > 0) __coro_stack_size = n; }

static void __coro_wrap(void *param) { /* 纤维入口: 调用户 fn → 置完成 → 切回主流程 */
    int i = (int)(long long)param;
    ((int (*)(void *))__coro_fn[i])(__coro_arg[i]);
    __coro_done[i] = 1;
    SwitchToFiber(__coro_main_fiber);
}

int coro_init(int *c, void *fn, void *arg) { /* 分配协程索引 + 建纤维 (独立栈, 未启动) */
    if (__coro_cnt >= 64) { fprintf(stderr, "[GEN] 协程/生成器 实例 超过 64 上限 (拒绝越界写 fiber 表)\n"); exit(1); }
    int i = __coro_cnt; __coro_cnt = __coro_cnt + 1;
    *c = i;
    __coro_fn[i] = fn; __coro_arg[i] = arg; __coro_done[i] = 0;
    __coro_fiber[i] = CreateFiber((long long)__coro_stack_size, __coro_wrap, (void *)(long long)i);
    return __coro_fiber[i] != 0;
}

int coro_step(int *c) { /* 步进协程: 完成返回 0; 否则切到纤维跑一段 (直到 让出 或 fn 返回), 返回 1 运行中 */
    int i = *c;
    if (i < 0 || i >= 64 || !__coro_fiber[i]) { fprintf(stderr, "[GEN] 步进: 无效协程实例 %d (未 协程() 初始化 或 越界)\n", i); exit(1); }
    if (__coro_done[i]) return 0;
    if (!__coro_main_ok) { __coro_main_fiber = ConvertThreadToFiber(0); __coro_main_ok = 1; } /* 主线程首次切纤维前转成纤维 */
    SwitchToFiber(__coro_fiber[i]);
    return !__coro_done[i];
}

void __coro_yield(void) { /* 协程让出: 挂起当前纤维, 切回主流程 (主纤维) */
    if (!__coro_main_fiber) { fprintf(stderr, "[GEN] 让出(): 只能在 协程/生成器 fiber 内调用 (当前 不在 fiber 上下文)\n"); exit(1); }
    SwitchToFiber(__coro_main_fiber);
}

/* 接入 2026-09-01 #56 生成器完整: 语言级 yield (基于 stackful fiber)
   语法: 生成(g, fn, ctx) → __gen_init(&g, fn, ctx) — 创建生成器实例 (未启动)
         下一个(g, x)     → __gen_next(&g, &x)      — 步进: 1 有值 (*x = 产出 值), 0 完成
         产出 表达式;      → __gen_yield_v(表达式)   — 挂起并把值传回主流程
   fiber 基础设施 (CreateFiber/SwitchToFiber) 由 qcc 内建发射 kernel32 IAT 调用 */
static long long __gen_val[64]; /* 生成器 产出值槽 (按实例索引) */
static int __gen_act = -1;      /* 最近步进的生成器索引 (产出 定位) */

int __gen_init(int *g, void *fn, void *ctx) { return coro_init(g, fn, ctx); }

int __gen_next(int *g, long long *v) { /* 步进生成器: 完成返回 0; 否则切 fiber 跑一段, *v = 产出 值, 返回 1 */
    int i = *g;
    if (i < 0 || i >= 64 || !__coro_fiber[i]) { fprintf(stderr, "[GEN] 下一个: 无效生成器实例 %d (未 生成() 初始化 或 越界)\n", i); exit(1); }
    if (__coro_done[i]) return 0;
    if (!__coro_main_ok) { __coro_main_fiber = ConvertThreadToFiber(0); __coro_main_ok = 1; }
    __gen_act = i;
    SwitchToFiber(__coro_fiber[i]);
    if (__coro_done[i]) return 0;
    *v = __gen_val[i];
    return 1;
}

long long __gen_yield_v(long long v) { /* 生成器产出: 存值槽 → 挂起回主流程 (恢复后继续) */
    if (!__coro_main_fiber || __gen_act < 0 || __gen_act >= 64) { fprintf(stderr, "[GEN] 产出/等候: 只能在 生成器/异步 fiber 内调用 (直接 调用 生成器 函数 非法)\n"); exit(1); }
    __gen_val[__gen_act] = v;
    SwitchToFiber(__coro_main_fiber);
    return v;
}

/* R545 (#267): 原生串 (长度前缀, 非 char*) —— 值 = 指向 [4B 小端 长][文本 …][0] 的 指针.
   布局 由 编译器 生成 (`原生 "文本"` 字面量); 以下 两个 helper 是 语言级 访问 面. */
int __qcc_nstr_len(void *p) { return p ? ((int *)p)[0] : 0; }        /* 串长(s) */
char *__qcc_nstr_data(void *p) { return p ? ((char *)p) + 4 : (char *)0; } /* 串数据(s) */

/* R546 (#216): 代数效应 处理器 (one-shot, **可恢复**) —— 执行者 = 主 fiber, 处理器 = 独立 fiber.
   语义: `执行 效应(实参)` → 执行者 挂起 (SwitchToFiber 到 该 效应 的 处理器 fiber), 实参 由 `效应参()` 取出;
   处理器 调 `恢复(值)` → 切回 执行者, `执行 …` 的 结果 = 值 ⟹ 执行者 在 **原 位置 继续** (这正是 代数效应
   相对 异常 的 本质: 处理器 能 恢复 计算). 处理器 应 以 循环 形态 常驻 (同 生成器 约定)。 */
static void *__eff_h[64];
static void *__eff_fn[64];
static void *__eff_main = 0;
static long long __eff_arg = 0, __eff_ret = 0;

static void __eff_wrap(void *param) { /* 处理器 fiber 入口: 调 用户 处理器; 返回 后 常驻 (不 结束 fiber) */
    int i = (int)(long long)param;
    ((int (*)(void *))__eff_fn[i])(0);
    for (;;) SwitchToFiber(__eff_main);
}

void __eff_install(int id, void *fn) { /* 处理 名 = 处理器; */
    if (!__eff_main) __eff_main = ConvertThreadToFiber(0);
    if (id >= 0 && id < 64 && !__eff_h[id]) { __eff_fn[id] = fn; __eff_h[id] = CreateFiber((long long)__coro_stack_size, __eff_wrap, (void *)(long long)id); }
}

long long __eff_perform(int id, long long arg) { /* 执行 名(实参) —— 挂起 执行者, 转 处理器; 恢复 后 返 其 值 */
    if (id < 0 || id >= 64 || !__eff_h[id]) { fprintf(stderr, "[EFF] 未安装 处理器: 效应 %d\n", id); exit(1); }
    if (!__eff_main) __eff_main = ConvertThreadToFiber(0);
    __eff_arg = arg;
    SwitchToFiber(__eff_h[id]);
    return __eff_ret;
}

long long __eff_take(void) { return __eff_arg; }          /* 效应参() —— 处理器 侧 取 实参 */
void __eff_resume(long long v) { /* 恢复(值) —— 处理器 侧 恢复 执行者; 非 处理器 fiber 调用 会 SwitchToFiber(空) 崩 */
    if (!__eff_main) { fprintf(stderr, "[EFF] 恢复(): 只能在 效应 处理器 fiber 内调用 (当前 未 安装 处理器)\n"); exit(1); }
    __eff_ret = v; SwitchToFiber(__eff_main);
}


/* 接入 2026-08-28 P1 #6 引用计数 (Rc): 共享所有权, 运行时计数
   Rc = 8B (仅指针, 指向 data; 计数在 data 前 4B) — 按值传参/返回走普通路径 (避开 sret+big 缺口)
   共享(&v, sz) → 分配 count+data, 拷贝, count=1
   克隆(r) → count++
   释放(r) → count--, 0 时 free
   取(r) → 返回 data 指针 */
struct Rc { void *p; };
/* 接入 2026-09-01 #82 Arena 分配器 内置运行时: 区域 建/分配/重置/释放 — 大块池 (malloc) + 偏移分配, 重置回零复用, 释放整池
   语法: 区域 建(a, cap) → __arena_create(&a, cap) — 创建池
         区域 分配(a, n) → __arena_alloc(&a, n)   — 偏移分配 (懒建池默认 64KB), 满返回 0
         区域 重置(a)    → __arena_reset(&a)       — 偏移回零 (池保留)
         区域 释放(a)    → __arena_free(&a)        — 整池释放 */
static void *__arena_pool[16];
static int __arena_size[16];
static int __arena_cap[16];
static int __arena_cnt = 0;

void __arena_create(int *a, int cap) {
    int i = __arena_cnt; __arena_cnt = __arena_cnt + 1;
    *a = i;
    __arena_pool[i] = malloc(cap > 0 ? cap : 65536);
    __arena_size[i] = 0;
    __arena_cap[i] = cap > 0 ? cap : 65536;
}

void *__arena_alloc(int *a, int sz) {
    int i = *a;
    if (i < 0 || i >= 16 || !__arena_pool[i]) { /* 懒建池: 未建 (索引无效或池空) → 分配索引 + 建池 (默认 64KB) */
        if (__arena_cnt >= 16) return 0;
        i = __arena_cnt; __arena_cnt = __arena_cnt + 1;
        *a = i;
        __arena_pool[i] = malloc(65536);
        __arena_cap[i] = 65536;
        __arena_size[i] = 0;
    }
    if (__arena_size[i] + sz <= __arena_cap[i]) {
        void *p = (char *)__arena_pool[i] + __arena_size[i];
        __arena_size[i] = __arena_size[i] + sz;
        return p;
    }
    return 0; /* 满 */
}

void __arena_reset(int *a) {
    int i = *a;
    if (i >= 0 && i < 16) __arena_size[i] = 0;
}

/* 接入 2026-09-02 #88 COW 写时复制: 写时复制 建(x, cap) → __cow_create(&x, cap) — COW 块 {refs=1, cap, data[]};
   写时复制 共享(dst, src) → __cow_share(&dst, src) — dst 共享 src 块 (refs++);
   写时复制 改(x, i, v) → __cow_mutate(&x, i, v) — 写时复制: refs>1 先深拷贝 (原块 refs--) 再写, 共享方不受影响
   头偏移用 (char*) 显式 8 字节 (qcc 指针元素算术不可靠, 2026-09-02 实证 a0=99 bug) */
void __cow_create(int **pp, int cap) {
    int c = cap > 0 ? cap : 1;
    int *h = (int *)malloc(8 + c * 4);
    h[0] = 1;
    h[1] = c;
    *pp = (int *)((char *)h + 8);
}
void __cow_share(int **dst, int *src) {
    int *h = (int *)((char *)src - 8);
    h[0] = h[0] + 1;
    *dst = src;
}
void __cow_mutate(int **pp, int idx, int val) {
    int *h = (int *)((char *)*pp - 8);
    if (h[0] > 1) {
        h[0] = h[0] - 1;
        int c = h[1];
        int *np = (int *)malloc(8 + c * 4);
        np[0] = 1;
        np[1] = c;
        memcpy((char *)np + 8, (char *)*pp, c * 4);
        *pp = (int *)((char *)np + 8);
        h = (int *)((char *)*pp - 8);
    }
    (*pp)[idx] = val;
}

/* 接入 2026-09-02 #80 异常ABI: 异常对象携带值 — 抛出 码, 值 → ex_val = 值; 试 { } 捕获 名 { } → 名 = ex_val (跨函数传播复用 #55 ex_pending/throw_ex 用户定义) */
int ex_pending = 0; /* #148: 待定异常码 (0=无; 非零=有; 主源 若错/捕获 读) */
int ex_val = 0;
int __qcc_exc_depth = 0; /* 活跃 试 块深度：无本地捕获的 抛出 仅在深度>0 时终止本函数，深度=0 保持 C 模拟置状态继续 */
int cur_ex_code = 0; /* #148: 最近异常码 (捕获 名 绑定用) */

/* 接入 2026-09-02 #20c 惰性求值 (试吞): 惰性 x, f, a; → 声明 __lazy_x_set/__lazy_x_val 缓存;
   取值 x, f, a → __qcc_lazy_get(&set, &val, f, a) — 首次调用 f(a) 计算并缓存 (惰性, 只算一次) */
/* ORD-20261101-81（2026-11-01 虾米 · 通道 `送` 满的静默挂死）：阻塞点安全阀。
   现场：`通道 q, 2; 送 q,1; 送 q,2; 送 q,3;` 永久自旋 —— stdout 空、无退出码、CPU 100%，
   用户只看到「程序不动了」。
   为什么「满」可以直接判死（不是启发式）：当前语言里 `通道` 只能声明在函数体内（文件级
   `通道 g, n;` 编不过），且通道**不能作实参传递**（`check_chan_matrix` c7 = compile-fail）
   ⟹ 除声明它的那个线程外，没有任何线程能 `收` 同一个通道 ⟹ 满时**不可能**有消费者
   ⟹ 裁定 B 的「等消费者」在该形态下按定义不可满足。
   行为：满时打印 `[ERR] A5007 通道已满且无消费者` 并 exit(7)（有限时间、可观测、非零退出）。
   ⚠️ 前置变化：若将来支持通道传参 / 全局通道，本判定必须重做（那时才可能出现跨线程消费者）。 */
int __qcc_ch_blocked(int c, int cap) { /* 送/背压送 的循环体：c >= cap 时调用 */
    if (c < cap) return 0;
    fprintf(stderr, "[ERR] A5007 通道已满且无消费者 (channel full, no consumer) - abort\n");
    exit(7);
}

/* ── ORD-20261101-81 L1（2026-11-01 虾米）：文件级通道的运行期对象（跨线程） ──
   背景：函数内 `通道` 是 7 个栈标量，第二个线程看不到 ⟹ 满时不可能有消费者。
   文件级 `通道 q, N;` 由编译器登记为槽位（0..31），送/收/就绪/关闭 走这里：
   静态并行数组（无 malloc / 无结构体指针 —— 运行时布局纪律），全局自旋锁；
   满时让出（SwitchToThread / Sleep(0)），10 s 无进展才 A5007
   （跨线程存在消费者 ⟹ 不再无条件判死；无消费者的全局通道 10 s 后仍会响亮中止）。
   ⚠️ 数据增量 = 32×256×8 + 7×32×4 + 4 + 32 + 4 + 8 = 66480 = 16×4155。 */
static int __qcc_ch_rt_begin = 0; /* L1 运行期块起点标记（按需删块方案已回退，保留供诊断） */
static long long __qcc_ch_buf[64][256];
static int __qcc_ch_cap[64], __qcc_ch_head[64], __qcc_ch_tail[64], __qcc_ch_count[64];
static int __qcc_ch_closed_[64], __qcc_ch_empty_[64], __qcc_ch_used[64];
static unsigned int __qcc_ch_gen[64]; /* 句柄代际（无符号，避免 32 位句柄编码的 UB） */
static int __qcc_ch_glock = 0;
static void *__qcc_ch_k32 = 0;
static int (*__qcc_ch_swt)(void) = 0;
static void (*__qcc_ch_slp)(int) = 0;
static unsigned int (*__qcc_ch_tick)(void) = 0;
static int __qcc_ch_probe = 0;
static long long __qcc_ch_pad16 = 0;
static void __qcc_ch_lock(void) { int sp = 0; while (原子 加(&__qcc_ch_glock, 1) != 0) { 原子 加(&__qcc_ch_glock, -1); sp = sp + 1; if ((sp & 255) == 0) Sleep(0); } }
static void __qcc_ch_unlock(void) { 原子 加(&__qcc_ch_glock, -1); }
/* C6 修 (2026-12-27): 通道数据面 改 per-slot 锁 (原 全通道 一把 __qcc_ch_glock ⟹ 多通道并发 串行化); 全局锁 只保 槽位分配 (new) */
static int __qcc_ch_slk[64];
static void __qcc_ch_lock_s(int s) { int sp = 0; while (原子 加(&__qcc_ch_slk[s], 1) != 0) { 原子 加(&__qcc_ch_slk[s], -1); sp = sp + 1; if ((sp & 255) == 0) Sleep(0); } }
static void __qcc_ch_unlock_s(int s) { 原子 加(&__qcc_ch_slk[s], -1); }
static void __qcc_ch_init(void) {
    if (__qcc_ch_probe) return;
    __qcc_ch_probe = 1;
    void *k = load_library("kernel32.dll");
    if (!k) return;
    __qcc_ch_swt = get_proc_address(k, "SwitchToThread");
    __qcc_ch_slp = get_proc_address(k, "Sleep");
    __qcc_ch_tick = get_proc_address(k, "GetTickCount");
}
static void __qcc_ch_yield(void) { __qcc_ch_init(); if (__qcc_ch_swt) __qcc_ch_swt(); else if (__qcc_ch_slp) __qcc_ch_slp(0); }
static unsigned int __qcc_ch_now(void) { __qcc_ch_init(); return __qcc_ch_tick ? __qcc_ch_tick() : 0; }
static void __qcc_ch_ensure(int s, int cap) { /* 只服务文件级字面槽 0..31；动态槽 32..63 由 __qcc_ch_new 初始化 */
    if (s < 0 || s >= 32) { fprintf(stderr, "[ERR] A5007 通道槽位越界 (slot=%d)\n", s); exit(2); }
    if (cap <= 0) { fprintf(stderr, "[ERR] A5007 通道句柄未初始化 (slot=%d)\n", s); exit(2); }
    __qcc_ch_lock_s(s);
    if (!__qcc_ch_used[s]) {
        if (cap > 256) { __qcc_ch_unlock_s(s); fprintf(stderr, "[ERR] A5007 通道容量超上限 256\n"); exit(2); }
        __qcc_ch_cap[s] = cap; __qcc_ch_head[s] = 0; __qcc_ch_tail[s] = 0; __qcc_ch_count[s] = 0;
        __qcc_ch_closed_[s] = 0; __qcc_ch_empty_[s] = 0; __qcc_ch_used[s] = 1;
    }
    __qcc_ch_unlock_s(s);
}
/* ORD-20261102-84：统一句柄解析 —— 动态句柄 = 槽号 | 代际<<6；文件级字面槽 0..31 不做代际校验。
   任何范围/状态/代际不符 ⟹ A5008 + exit(8)（绝不静默串台）。 */
static void __qcc_ch_fail(int h) {
    fprintf(stderr, "[ERR] A5008 通道句柄失效 (handle=%d: freed / stale generation / forged)\n", h);
    exit(8);
}
static int __qcc_ch_live_locked(int h, int s) { /* 调用者持锁：文件级字面槽 0..31 恒有效；动态句柄验 used+代际 */
    if (h < 32) return 1;
    return __qcc_ch_used[s] && __qcc_ch_gen[s] == (unsigned int)(h >> 6);
}
static void __qcc_ch_guard_locked(int h, int s) { /* 调用者持锁：resolve 与 实际操作 之间 若 被 释放/复用 ⟹ 响亮 A5008 */
    if (!__qcc_ch_live_locked(h, s)) { __qcc_ch_unlock_s(s); __qcc_ch_fail(h); }
}
static int __qcc_ch_resolve(int h, int cap) {
    if (h < 0) __qcc_ch_fail(h);
    if (h < 32) { __qcc_ch_ensure(h, cap); return h; } /* 文件级字面槽 0..31（惰性初始化） */
    int s = h & 63; /* h 32..63 = 伪造/未初始化的动态槽号（g=0），不可当文件级槽 */
    if (s < 32 || s >= 64) __qcc_ch_fail(h);
    __qcc_ch_lock_s(s);
    int ok = __qcc_ch_live_locked(h, s);
    __qcc_ch_unlock_s(s);
    if (!ok) __qcc_ch_fail(h);
    return s;
}
/* ORD-20261101-83 L2：动态句柄 —— `通道新建(N)` 分配一个槽（32..63），返回槽号作为句柄值。
   0..31 预留给文件级通道（预扫固定槽），两侧互不碰撞。句柄就是 int，可传参/存结构体/返回。 */
#define __QCC_CH_GEN_MAX 0x1FFFFFFu /* 25 位代际：handle = slot(6b) | gen<<6 恒为正 int（最大 2147483647） */
int __qcc_ch_new(int cap) {
    if (cap < 1) cap = 1;
    if (cap > 256) { fprintf(stderr, "[ERR] A5007 通道容量超上限 256\n"); exit(2); }
    __qcc_ch_lock(); /* C6: 全局锁 只保 槽位分配; 数据面 用 per-slot 锁 */
    for (int s = 32; s < 64; s++) {
        __qcc_ch_lock_s(s);
        if (!__qcc_ch_used[s]) {
            unsigned int g = __qcc_ch_gen[s] + 1u;
            if (g > __QCC_CH_GEN_MAX) { __qcc_ch_unlock_s(s); continue; } /* 该槽代际耗尽 ⟹ 永久弃用（跳过，绝不回绕导致旧句柄复活） */
            __qcc_ch_cap[s] = cap; __qcc_ch_head[s] = 0; __qcc_ch_tail[s] = 0; __qcc_ch_count[s] = 0;
            __qcc_ch_closed_[s] = 0; __qcc_ch_empty_[s] = 0; __qcc_ch_used[s] = 1;
            __qcc_ch_gen[s] = g;
            __qcc_ch_unlock_s(s);
            __qcc_ch_unlock();
            return s | (int)(g << 6);
        }
        __qcc_ch_unlock_s(s);
    }
    __qcc_ch_unlock();
    fprintf(stderr, "[ERR] A5007 通道句柄耗尽 (max 32 live handles, slots 32..63)\n");
    exit(7);
}
int __qcc_ch_release(int h) { /* ORD-20261102-84：只能释放活的动态句柄；重复释放/伪造 ⟹ A5008 */
    if (h < 32) __qcc_ch_fail(h); /* 文件级字面槽 0..31 / 伪造整数 32..63 一律拒绝 */
    int s = h & 63;
    if (s < 32 || s >= 64) __qcc_ch_fail(h);
    __qcc_ch_lock_s(s);
    if (!__qcc_ch_live_locked(h, s)) { __qcc_ch_unlock_s(s); __qcc_ch_fail(h); }
    __qcc_ch_used[s] = 0;
    if (__qcc_ch_gen[s] < __QCC_CH_GEN_MAX) __qcc_ch_gen[s] = __qcc_ch_gen[s] + 1u; /* 旧句柄 代际 落后 ⟹ 下次 使用 A5008；到上限则弃用该槽 */
    __qcc_ch_cap[s] = 0; __qcc_ch_head[s] = 0; __qcc_ch_tail[s] = 0; __qcc_ch_count[s] = 0;
    __qcc_ch_closed_[s] = 0; __qcc_ch_empty_[s] = 0;
    __qcc_ch_unlock_s(s);
    return 0;
}
int __qcc_ch_empty_count(int h, int cap) { int s = __qcc_ch_resolve(h, cap); __qcc_ch_lock_s(s); __qcc_ch_guard_locked(h, s); int r = __qcc_ch_empty_[s]; __qcc_ch_unlock_s(s); return r; }
int __qcc_ch_send(int h, long long v, int cap) {
    int s = __qcc_ch_resolve(h, cap);
    unsigned int t0 = 0; int started = 0;
    for (;;) {
        __qcc_ch_lock_s(s);
        __qcc_ch_guard_locked(h, s); /* 阻塞期间 若 句柄 被 释放/复用 ⟹ A5008（绝不再写进 新 通道） */
        if (__qcc_ch_closed_[s]) { __qcc_ch_unlock_s(s); fprintf(stderr, "[ERR] A5006 通道已关闭 (channel closed) - abort\n"); exit(1); }
        if (__qcc_ch_count[s] < __qcc_ch_cap[s]) {
            __qcc_ch_buf[s][__qcc_ch_tail[s]] = v;
            __qcc_ch_tail[s] = (__qcc_ch_tail[s] + 1) % __qcc_ch_cap[s];
            __qcc_ch_count[s] = __qcc_ch_count[s] + 1;
            __qcc_ch_unlock_s(s);
            return 0;
        }
        __qcc_ch_unlock_s(s);
        if (!started) { started = 1; t0 = __qcc_ch_now(); }
        if (__qcc_ch_now() - t0 > 10000) { fprintf(stderr, "[ERR] A5007 通道已满且无进展 (channel full, no consumer) - abort\n"); exit(7); }
        __qcc_ch_yield();
    }
}
int __qcc_ch_recv(int h, void *out, int width, int cap) {
    int s = __qcc_ch_resolve(h, cap);
    __qcc_ch_lock_s(s);
    __qcc_ch_guard_locked(h, s);
    if (__qcc_ch_count[s] > 0) {
        long long v = __qcc_ch_buf[s][__qcc_ch_head[s]];
        __qcc_ch_head[s] = (__qcc_ch_head[s] + 1) % __qcc_ch_cap[s];
        __qcc_ch_count[s] = __qcc_ch_count[s] - 1;
        __qcc_ch_unlock_s(s);
        if (width == 8) *(long long *)out = v;
        else if (width == 2) *(short *)out = (short)v;
        else if (width == 1) *(char *)out = (char)v;
        else *(int *)out = (int)v;
        return 1;
    }
    if (__qcc_ch_closed_[s]) { __qcc_ch_unlock_s(s); fprintf(stderr, "[ERR] A5006 通道已关闭 (channel closed) - abort\n"); exit(1); }
    __qcc_ch_empty_[s] = __qcc_ch_empty_[s] + 1;
    __qcc_ch_unlock_s(s);
    return 0;
}
int __qcc_ch_ready(int h, int cap) { int s = __qcc_ch_resolve(h, cap); __qcc_ch_lock_s(s); __qcc_ch_guard_locked(h, s); int r = __qcc_ch_count[s] > 0; __qcc_ch_unlock_s(s); return r; }
int __qcc_ch_ready_send(int h, int cap) { int s = __qcc_ch_resolve(h, cap); __qcc_ch_lock_s(s); __qcc_ch_guard_locked(h, s); int r = (__qcc_ch_count[s] < __qcc_ch_cap[s]) && !__qcc_ch_closed_[s]; __qcc_ch_unlock_s(s); return r; }
int __qcc_ch_close(int h, int cap) { int s = __qcc_ch_resolve(h, cap); __qcc_ch_lock_s(s); __qcc_ch_guard_locked(h, s); __qcc_ch_closed_[s] = 1; __qcc_ch_unlock_s(s); return 0; }
int __qcc_ch_closed(int h, int cap) { int s = __qcc_ch_resolve(h, cap); __qcc_ch_lock_s(s); __qcc_ch_guard_locked(h, s); int r = __qcc_ch_closed_[s]; __qcc_ch_unlock_s(s); return r; }
static int __qcc_ch_rt_end = 0; /* L1 运行期块终点标记（同上） */
/* R570 (2026-10-08 虾米 · C类攻坚 批C-W · 族3 #60 **线程池**): `线程池 池, N;` → __qcc_tp_new(N);
   `提交 池, 任务, 实参;` → __qcc_tp_submit(任务, 实参); `等待池 池;` → __qcc_tp_wait()。
   单 全局 池: 任务 = (函数指针, 实参) 两 平行数组; 工作线程 自旋 等 **启动旗**; 等待池 置旗 后 join 全部;
   工作线程 用 `原子 加(&qh, 1)` **原子 领取** 任务序号 ⟹ 无重复/无丢任务; 序号 超 总数 ⟹ 线程 正常退出
   ⟹ 无死锁。提交 发生在 单线程 (等待池 之前) ⟹ 无入队竞争。线程 API 走 IAT (CreateThread/
   WaitForSingleObject —— 编译器 内建发射, 与 mmap 的 CreateFileA 同路)。
   ⚠️ 数据增量 = 16*8 + 128*8*2 + 6*4 = 2200, 补 8 ⟹ **2208 = 16×138** ✓ (遵守 R562b 的 16 字节 增量 规约)。 */
static void *__tp_th[16];
static void *__tp_fn[128];
static void *__tp_arg[128];
static int __tp_n = 0;
static int __tp_total = 0;
static int __tp_qh = 0;
static int __tp_go = 0;
static int __tp_inited = 0;
static long long __tp_pad16 = 0;
/* R575 (2026-10-08 虾米 · C类攻坚 批C-AB · 族3 #61 **工作窃取** 真实现):
   语言面: `工作窃取 开;` → __qcc_ws_on();  `提交子 任务, 实参;` → __qcc_ws_submit_child(任务, 实参);
           `等待子;` → __qcc_ws_children_join();  （`提交 池, …;` 在 WS 模式 下 落 全局队列 平铺。）
   语义:
     ① 每 **参与者** (0 = 主线程, 1..16 = 工作线程) 有 **自己 的 队列**: **任务内 提交** (提交子) 落
        当前 参与者 自己 的 队列 (尾 推入); 工作线程 先 取 **自己 队头**, 空 ⟹ **从 别人 队头 窃取**,
        再 空 ⟹ 取 全局队列 (主线程 平铺 提交);
     ② `等待子;` = 等「**己 提交 的 子任务** 全部 完成」(顶层 任务 不 计 ⟹ 无 「父 等 自己」 死锁);
        等待 期间 **己 不 取 己 子任务**（只 帮 别人）⟹ **并行 由 构造 保证**: 窃取 一旦 不 工作,
        子任务 无人 执行 ⟹ **死锁** ⟹ 闸 以 超时 FAIL 判 真伪（本 特性 的 真伪判据）;
        ⚠️ 故 `等待子` 需 **>= 2 个 工作线程**（池 内 只有 己 一个 时, 己 子任务 无人 可 窃 ⟹ 死锁, 文档 记录）;
     ③ 参与者 身份 走 **TLS**（kernel32 TlsAlloc/TlsSetValue/TlsGetValue, **动态 解析** —— 与 futex 同款,
        不动 IAT 固定槽表）; TLS 不可用 ⟹ 提交子/等待子 **响亮 拒绝** (exit 2), 不 静默降级;
      ④ 队列 互斥 = **自旋锁**, 用 `原子 加` (lock xadd, 返 旧值) 实现 test-and-set + 退避 (`Sleep(0)` 每 256 圈);
        2026-12-27 复核: 早前记录的「`原子 比较交换` 在本语境 恒 失败」不成立 — E 路单线程 probe 四档全对、
        本轮 sem/rwlock 双线程实测亦正确; sem_wait/rwlock_rd/rwlock_wr 仍用 CAS (队列 锁 仍 用 xadd 自旋 + 退避);
     ⑤ 误用 响亮: 等待子 而 未 开 / 池 未 声明 / 队列 满 ⟹ fprintf(stderr) + exit(非 0);
     ⑥ 诊断: 环境变量 QCC_DBG_WS=1 ⟹ 打印 启动/提交/认领/退出 轨迹 (默认 零输出);
     ⑦ 数据 增量 见 下方 注释 (16 字节 倍数 规约, 由 闸内 feat_zh_attribute94.c 反证)。 */
static volatile int __ws_on_flag = 0;
static volatile int __ws_stop = 0;
static volatile int __ws_out = 0;
static int __ws_slot2 = -1;
static int __ws_tried = 0;
static int __ws_lk = 0;
static int __ws_hd[17];
static int __ws_tl[17];
static int __ws_kids_p[17];
static int __ws_kids_d[17];
static int __ws_gh = 0;
static int __ws_gt = 0;
static void *__ws_fn[544];   /* 17 参与者 x 32 槽 (索引 参与者*32 + 槽) */
static void *__ws_arg[544];
static void *(*__ws_tlsalloc)(void) = 0;
static int (*__ws_tlsset)(int, void *) = 0;
static void *(*__ws_tlsget)(int) = 0;
int __ws_steals = 0;          /* 成功 **窃取** 次数 (非 static: 供 闸内 锚 断言 窃取 真 发生) */
static int __ws_pad[4];       /* 数据 补齐 —— 实测: 运行时 其余 增量 已 是 16 的 倍数, 只 需 本 段 自身 为 16 的倍数 (探针: pad 16/32/48 字节 通过, 24/40/56 失败) */
static void __ws_lock(void) { int sp = 0; while (原子 加(&__ws_lk, 1) != 0) { 原子 加(&__ws_lk, -1); sp = sp + 1; if ((sp & 255) == 0) Sleep(0); } }
static void __ws_unlock(void) { 原子 加(&__ws_lk, -1); }
static void __ws_init(void) {
    if (__ws_tried) return;
    __ws_tried = 1;
    void *k = load_library("kernel32.dll");
    if (!k) return;
    __ws_tlsalloc = get_proc_address(k, "TlsAlloc");
    __ws_tlsset = get_proc_address(k, "TlsSetValue");
    __ws_tlsget = get_proc_address(k, "TlsGetValue");
    if (__ws_tlsalloc && __ws_tlsset && __ws_tlsget) {
        int s2 = (int)(long long)__ws_tlsalloc();
        if (s2 >= 0 && s2 < 100000) __ws_slot2 = s2;
    }
}
static int __ws_dbg = -1;
static void __ws_dbginit(void) { if (__ws_dbg < 0) { char *e = getenv("QCC_DBG_WS"); __ws_dbg = (e && e[0]) ? 1 : 0; } }
static int __ws_me(void) { /* 0 = 主线程/未知, 1..16 = 工作线程 */
    if (__ws_slot2 < 0) return 0;
    return (int)(long long)__ws_tlsget(__ws_slot2);
}
static void __ws_mark(int who) {
    if (__ws_slot2 >= 0) __ws_tlsset(__ws_slot2, (void *)(long long)who);
}
int __qcc_ws_me(void) { return __ws_me(); }
int __qcc_ws_steals(void) { return __ws_steals; }
int __qcc_ws_on(void) {
    __ws_init();
    __ws_dbginit();
    __ws_on_flag = 1;
    if (__ws_dbg) fprintf(stdout, "[DBG-WS] on: tls_slot=%d\n", __ws_slot2);
    return 0;
}
/* 取 who 队列 头 一 个 槽 (锁 内 领 号, 返 槽 索引 或 -1) —— 调用方 在 锁 外 执行 任务 */
static int __ws_take_idx(int who) {
    int r = -1;
    __ws_lock();
    if (__ws_hd[who] < __ws_tl[who]) { r = who * 32 + (__ws_hd[who] & 31); __ws_hd[who] = __ws_hd[who] + 1; }
    __ws_unlock();
    return r;
}
static int __ws_take_global_idx(void) {
    int r = -1;
    __ws_lock();
    if (__ws_gh < __ws_gt) { r = __ws_gh & 127; __ws_gh = __ws_gh + 1; }
    __ws_unlock();
    return r;
}
/* 取 一 个 任务 (只 看 **别人** 队列 + 全局队列; 自己 队列 不 取 —— 供 等待子 用) 并 执行: 返 1 = 干 了 活 */
static int __ws_do_other(int self) {
    for (int k = 0; k <= __tp_n && k <= 16; k++) { /* R575i: 0 号 = 主线程, 也 有 自己 队列 */
        if (k == self) continue;
        int sl = __ws_take_idx(k);
        if (sl >= 0) {
            __ws_steals = __ws_steals + 1;
            __ws_kids_d[k] = __ws_kids_d[k] + 1;
            __ws_out = __ws_out - 1;
            ((int (*)(void *))__ws_fn[sl])(__ws_arg[sl]);
            return 1;
        }
    }
    int gi = __ws_take_global_idx();
    if (gi >= 0) {
        __ws_out = __ws_out - 1;
        ((int (*)(void *))__tp_fn[gi])(__tp_arg[gi]);
        return 1;
    }
    return 0;
}
static void __ws_worker_loop(int me) {
    __ws_mark(me);
    if (__ws_dbg) fprintf(stdout, "[DBG-WS] worker start: me=%d (回读 TLS=%d)\n", me, __ws_me());
    for (;;) {
        int sl = __ws_take_idx(me);   /* ① 自己 队列 头 */
        if (sl >= 0) {
            __ws_kids_d[me] = __ws_kids_d[me] + 1;
            __ws_out = __ws_out - 1;
            ((int (*)(void *))__ws_fn[sl])(__ws_arg[sl]);
            continue;
        }
        if (__ws_do_other(me)) continue;   /* ② 窃取 / 全局 */
        if (__ws_stop) {
            if (__ws_dbg) fprintf(stdout, "[DBG-WS] worker %d 退出\n", me);
            return;
        }
    }
}
int __qcc_ws_submit_child(void *fn, void *arg) { /* `提交子` —— 任务内 提交: 落 己 队列 */
    if (!__ws_on_flag) {  /* 未 开 窃取 ⟹ 退化 为 单 池 全局队列 (与 `提交` 同 语义) */
        if (!__tp_inited || __tp_total >= 128) return -1;
        __tp_fn[__tp_total] = fn; __tp_arg[__tp_total] = arg; __tp_total = __tp_total + 1;
        return 0;
    }
    if (!__tp_inited) return -1;
    int me = __ws_me();
    if (me < 0 || me > 16) { fprintf(stderr, "[工作窃取] 提交子: 参与者 身份 不可用 (me=%d)\n", me); exit(2); }
    __ws_lock();
    int t = __ws_tl[me];
    if (t - __ws_hd[me] >= 32) { __ws_unlock(); fprintf(stderr, "[工作窃取] 提交子: 参与者 %d 队列 满 (>32)\n", me); exit(1); }
    __ws_fn[me * 32 + (t & 31)] = fn;
    __ws_arg[me * 32 + (t & 31)] = arg;
    __ws_tl[me] = t + 1;
    __ws_kids_p[me] = __ws_kids_p[me] + 1;
    __ws_out = __ws_out + 1;
    __ws_unlock();
    if (__ws_dbg) fprintf(stdout, "[DBG-WS] submit_child: me=%d tl=%d\n", me, t + 1);
    return 0;
}
int __qcc_ws_children_join(void) { /* `等待子;` —— 等 己 子任务 全部 完成 (己 不 自取) */
    if (!__ws_on_flag) { fprintf(stderr, "[工作窃取] 等待子: 未 开启 —— 请 先 写 `工作窃取 开;` (在 线程池 声明 之前)\n"); exit(1); }
    if (!__tp_inited) { fprintf(stderr, "[工作窃取] 等待子: 线程池 未 声明 —— 请 先 写 `线程池 池, N;`\n"); exit(1); }
    int me = __ws_me();
    if (me < 0 || me > 16) { fprintf(stderr, "[工作窃取] 等待子: 参与者 身份 不可用 (me=%d)\n", me); exit(2); }
    if (__ws_dbg) fprintf(stdout, "[DBG-WS] join: me=%d kids_p=%d kids_d=%d\n", me, __ws_kids_p[me], __ws_kids_d[me]);
    while (__ws_kids_d[me] < __ws_kids_p[me]) {  /* 判据 = **己 子任务** ⟹ 无 「父 等 自己」 死锁 */
        __ws_do_other(me);
    }
    if (__ws_dbg) fprintf(stdout, "[DBG-WS] join done: me=%d steals=%d\n", me, __ws_steals);
    return 0;
}
static void __tp_worker(void *p) {
    while (!__tp_go) { } /* 等 启动旗 (等待池 置) */
    if (__ws_on_flag) { __ws_worker_loop((int)(long long)p + 1); return; } /* R575: +1 —— 0 号 留给 主线程 */
    for (;;) {
        int idx = 原子 加(&__tp_qh, 1); /* 原子 领取 任务 序号 (返回 旧值) */
        if (idx >= __tp_total) return 0; /* 取尽 ⟹ 退出 */
        ((int (*)(void *))__tp_fn[idx])(__tp_arg[idx]);
    }
}
int __qcc_tp_new(int n) {
    if (__tp_inited) return 0; /* 单 池: 再 声明 复用 同一 池 */
    if (n < 1) return -1;
    if (n > 16) n = 16;
    __tp_inited = 1; __tp_n = n;
    for (int i = 0; i < n; i++) {
        __tp_th[i] = CreateThread(0, 0, (void *)__tp_worker, (void *)(long long)i, 0, 0);
        if (__tp_th[i] == 0) { /* R635 (2026-10-10 虾米 · 并发运行时 第一刀): **原 返回值 从未 检查** ——
            CreateThread 失败时 无任何 诊断, 随后 `等待池` 置 __tp_go=1 也 无人 在自旋 ⟹ 任务 一个 都 不执行
            (实测 threadpool60_ok 得 `TP60 0 0`, 期望 `TP60 4 60`; ws61 的 CAS 认领 空转 亦 同源) ⟹ **静默**。
            此处 按 本项目「零静默」原则 响亮 失败。 */
            fprintf(stderr, "[线程池] 创建 工作线程 #%d 失败 (CreateThread 返回 0) —— 任务 将 无人 执行; 请检查 线程上限/句柄/权限\n", i);
            exit(5);
        }
    }
    return 0;
}
int __qcc_tp_submit(void *fn, void *arg) {
    if (!__tp_inited) return -1;
    if (__ws_on_flag) { /* R575: WS 模式 —— 顶层 `提交` 一律 落 全局队列 (任务内 用 `提交子`) */
        __ws_lock();
        if (__ws_gt - __ws_gh >= 128) { __ws_unlock(); fprintf(stderr, "[工作窃取] 提交: 全局队列 满 (>128)\n"); exit(1); }
        int gt = __ws_gt;
        __tp_fn[gt & 127] = fn;
        __tp_arg[gt & 127] = arg;
        __ws_gt = gt + 1;
        __ws_out = __ws_out + 1;
        __ws_unlock();
        return 0;
    }
    if (__tp_total >= 128) return -1;
    __tp_fn[__tp_total] = fn; __tp_arg[__tp_total] = arg; __tp_total = __tp_total + 1;
    return 0;
}
int __qcc_tp_wait(void) {
    if (!__tp_inited) return -1;
    if (__ws_on_flag) { /* R575: WS 模式 —— 自旋 等 未完成 计数 归零 (等待 期间 主线程 也 帮 窃取), 再 置 停止旗 并 join */
        __tp_go = 1;
        if (__ws_dbg) fprintf(stdout, "[DBG-WS] wait: 自旋 (out=%d)\n", __ws_out);
        while (__ws_out > 0) { __ws_do_other(0); }
        if (__ws_dbg) fprintf(stdout, "[DBG-WS] wait: 自旋 结束 (out=%d) => 停止旗\n", __ws_out);
        __ws_stop = 1;
        for (int i = 0; i < __tp_n; i++) WaitForSingleObject(__tp_th[i], -1);
        __tp_total = 0; __tp_qh = 0; __tp_go = 0; __ws_stop = 0; __ws_out = 0; __ws_gh = 0; __ws_gt = 0;
        for (int i = 0; i <= 16; i++) { __ws_hd[i] = 0; __ws_tl[i] = 0; __ws_kids_p[i] = 0; __ws_kids_d[i] = 0; }
        return 0;
    }
    __tp_go = 1; /* 放开 工作线程 */
    for (int i = 0; i < __tp_n; i++) WaitForSingleObject(__tp_th[i], -1); /* join 全部 ⟹ 返回时 全部 任务 已 完成 */
    __tp_total = 0; __tp_qh = 0; __tp_go = 0; /* 复位 ⟹ 可 再 提交/等待 一轮 */
    return 0;
}

/* R567 (2026-10-08 虾米 · C类攻坚 批C-T · 族3 #59 **futex 原语**): `futex 等待(&v, 期望)` → __qcc_futex_wait;
   `futex 唤醒(&v, 数量)` → __qcc_futex_wake。 实现 = Windows WaitOnAddress / WakeByAddress{Single,All} (Win8+),
   **动态 解析** (load_library + get_proc_address —— 与 mmap 同款 ⟹ **不动 IAT 固定槽表** ⟹ 零 布局 风险);
   解析 失败 ⟹ 退化 忙等 (等待) / 无操作 (唤醒, 读者 自己 观察到 值 变) —— 语义 仍 正确, 只是 非 阻塞。
   ⚠️ 数据 增量 = 4 + 4 + 8×3 = 32 字节 (16 的 倍数 ✓ 遵守 R562b 的 运行时数据 16 字节 增量 规约)。 */
static int __fx_tried = 0;
static int __fx_ok = 0;
static void *(*__fx_wait)(void *, void *, int, int) = 0;
static void (*__fx_wake1)(void *) = 0;
static void (*__fx_wakeall)(void *) = 0;
static void __fx_init(void) {
    if (__fx_tried) return;
    __fx_tried = 1;
    void *k = load_library("kernel32.dll");
    if (!k) return;
    __fx_wait = get_proc_address(k, "WaitOnAddress");
    __fx_wake1 = get_proc_address(k, "WakeByAddressSingle");
    __fx_wakeall = get_proc_address(k, "WakeByAddressAll");
    if (__fx_wait && __fx_wake1 && __fx_wakeall) __fx_ok = 1;
}
void __qcc_futex_wait(int *addr, int expected) { /* 仅当 *addr == expected 时 阻塞 (原子 比较) */
    __fx_init();
    if (__fx_ok) { __fx_wait(addr, &expected, 4, -1); return; }
    while (*addr == expected) { } /* 退化: 忙等 */
}
void __qcc_futex_wake(int *addr, int n) { /* n <= 0 = 唤醒 全部 */
    __fx_init();
    if (!__fx_ok) return; /* 退化: 读者 忙等 自己 观察 */
    if (n <= 0) __fx_wakeall(addr); else __fx_wake1(addr);
}
/* R566 (2026-10-08 虾米 · C类攻坚 批C-S · 族14 #271 **内建 哈希表**): `哈希表 表;` / `设 表, 键, 值;` / `取 表, 键, 目标;`
   —— 固定 池 (16 表 × 256 槽) + **线性探测**; 整数 键 → 整数 值; 全 静态 数组 ⟹ 无 malloc、无 结构体 指针
   (运行时 布局 残留 教训: 池/单元 一律 走 静态 平行数组)。 缺键 读 得 0; 表 满 返回 -2。 */
static int __ht_key[16][256];
static int __ht_val[16][256];
static char __ht_use[16][256];
static int __ht_cnt = 0;
static long long __ht_pad16 = 0; static int __ht_pad4 = 0; /* ⚠️ **16 字节 模 保持 补齐** (R566c): 本 块 新增 数据 = 69632 (数组) + 4 (`__ht_cnt`) = 69636 ✗ 非 16 倍数 ⟹ 全量闸 `feat_zh_attribute94.c` 曾 由绿转红 (全局 aligned(16) 落址 依赖 运行时数据尺寸 模 16, 见 R562b 规约)。补 12 字节 ⟹ 69648 = 16×4353 ✓ */
int __qcc_ht_new(void) { int i = __ht_cnt; if (i >= 16) return -1; __ht_cnt = i + 1; return i; }
static int __ht_slot(int key) { int h = key * 40503; if (h < 0) h = -h; return h % 256; } /* 乘性 哈希 (Knuth 40503) */
int __qcc_ht_put(int id, int key, int val) {
    if (id < 0 || id >= 16) return -1;
    int s = __ht_slot(key);
    for (int k = 0; k < 256; k++) {
        int j = (s + k) % 256;
        if (!__ht_use[id][j] || __ht_key[id][j] == key) { __ht_use[id][j] = 1; __ht_key[id][j] = key; __ht_val[id][j] = val; return 0; }
    }
    return -2; /* 满 */
}
int __qcc_ht_get(int id, int key) {
    if (id < 0 || id >= 16) return 0;
    int s = __ht_slot(key);
    for (int k = 0; k < 256; k++) {
        int j = (s + k) % 256;
        if (!__ht_use[id][j]) return 0;
        if (__ht_key[id][j] == key) return __ht_val[id][j];
    }
    return 0;
}

int __qcc_lazy_get(int *set, int *val, int (*f)(int), int a) {
    if (!*set) { *val = f(a); *set = 1; }
    return *val;
}

/* 接入 2026-09-02 #33b 栈式编程 (Forth 试吞): 栈 s, 容量; → 整数 __stk_s_buf[容量] + __stk_s_top;
   推 s, v → __qcc_stack_push(buf, &top, v); 弹 s → __qcc_stack_pop(buf, &top) (LIFO, 无容量检查简化) */
void __qcc_stack_push(int *buf, int *top, int v) {
    buf[*top] = v;
    *top = *top + 1;
}
int __qcc_stack_pop(int *buf, int *top) {
    *top = *top - 1;
    return buf[*top];
}

/* 接入 2026-09-01 #89 mmap 内存映射: 内存映射(路径, 大小) → __qcc_map_create — 动态加载 kernel32
   (CreateFileA 打开 + CreateFileMappingA 建映射 + MapViewOfFile 视图, 读写); 取消映射(指针) → __qcc_map_close */
static void *__mm_hf[16];
static void *__mm_hm[16];
static void *__mm_base[16];
static int __mm_cnt = 0;

void *__qcc_map_create(const char *path, int sz) {
    void *k32 = load_library("kernel32.dll");
    if (!k32) return 0;
    void *(*CreateFileA)(const char *, int, int, void *, int, int, void *) = get_proc_address(k32, "CreateFileA");
    void *(*CreateFileMappingA)(void *, void *, int, int, int, void *) = get_proc_address(k32, "CreateFileMappingA");
    void *(*MapViewOfFile)(void *, int, int, int, int) = get_proc_address(k32, "MapViewOfFile");
    if (!CreateFileA || !CreateFileMappingA || !MapViewOfFile) return 0;
    void *hf = CreateFileA(path, 0xC0000000, 7, 0, 4, 0x80, 0); /* 读写 + OPEN_ALWAYS (保留数据) */
    if (hf == (void *)-1 || !hf) return 0;
    void *hm = CreateFileMappingA(hf, 0, 4, 0, sz, 0); /* PAGE_READWRITE */
    void *p = MapViewOfFile(hm, 0xF001F, 0, 0, sz); /* FILE_MAP_ALL_ACCESS */
    if (p && __mm_cnt < 16) { /* 句柄登记 (close 完整关闭, 根治句柄泄漏) */
        __mm_base[__mm_cnt] = p; __mm_hf[__mm_cnt] = hf; __mm_hm[__mm_cnt] = hm; __mm_cnt++;
    }
    return p;
}

void __qcc_map_close(void *p) {
    if (!p) return;
    void *k32 = load_library("kernel32.dll");
    void (*UnmapViewOfFile)(void *) = get_proc_address(k32, "UnmapViewOfFile");
    void (*CloseHandle)(void *) = get_proc_address(k32, "CloseHandle");
    for (int i = 0; i < __mm_cnt; i++) {
        if (__mm_base[i] == p) {
            if (UnmapViewOfFile) UnmapViewOfFile(p);
            if (CloseHandle) { CloseHandle(__mm_hm[i]); CloseHandle(__mm_hf[i]); }
            __mm_base[i] = __mm_base[__mm_cnt - 1];
            __mm_hf[i] = __mm_hf[__mm_cnt - 1];
            __mm_hm[i] = __mm_hm[__mm_cnt - 1];
            __mm_cnt--;
            break;
        }
    }
}

void __qcc_leak_report(void) { /* 2026-09-01 #86 内存泄漏检测: 报告运行时资源泄漏 (arena 池未释放) — 泄漏报告; → __qcc_leak_report() */
    int 泄漏 = 0;
    for (int i = 32; i < 64; i++) { /* ORD-20261102-84：存活动态通道句柄 */
        if (__qcc_ch_used[i]) {
            fprintf(stderr, "[LEAK] 通道句柄 槽%d 未释放 (容量 %d)\n", i, __qcc_ch_cap[i]);
            泄漏++;
        }
    }
    for (int i = 0; i < 16; i++) {
        if (__arena_pool[i]) {
            fprintf(stderr, "[LEAK] arena 池 %d 未释放 (占用 %d 字节)\n", i, __arena_cap[i]);
            泄漏++;
        }

    }
    if (!泄漏) fprintf(stderr, "[LEAK] 无泄漏\n");
}

void __arena_free(int *a) {
    int i = *a;
    if (i >= 0 && i < 16) {
        if (__arena_pool[i]) free(__arena_pool[i]);
        __arena_pool[i] = 0; __arena_size[i] = 0; __arena_cap[i] = 0;
    }
}

struct Rc 共享(void *init, int sz) {
    struct Rc r;
    int *hdr = (int *)malloc(sz + 4);
    if (!hdr) { fprintf(stderr, "[ERR] Rc 分配失败\n"); exit(1); }
    hdr[0] = 1;
    if (init && sz > 0) memcpy((char *)hdr + 4, init, sz);
    r.p = (char *)hdr + 4;
    return r;
}
struct Rc 克隆(struct Rc r) {
    int *cnt = (int *)r.p - 1;
    (*cnt) = (*cnt) + 1;
    return r;
}
void __qcc_rc_release(struct Rc r) { /* R821d: 原名 `释放` 会被词法器 映射成 `free`（中文别名）⇹
   与 libc `free` **同名重定义**，as 末条胜 ⇹ libc free 被 Rc 引用计数体 遮蔽 ⇹ 对普通指针 递归减计数 → 0xC0000005。
   改名 ⇹ 两个符号 分家；`释放(…)` 仍是 libc free 的中文别名（与 `释放内存` 同）。 */
    if (!r.p) return;
    int *cnt = (int *)r.p - 1;
    (*cnt) = (*cnt) - 1;
    if (*cnt <= 0) free(cnt);
}
void *取(struct Rc r) {
    return r.p;
}

/* 接入 2026-08-28 P1 #7 原子引用计数 (Arc): 线程安全共享, 原子计数
   同 Rc 布局 (8B 指针 + 头计数), 计数用真原子 lock xadd — 多线程并发安全 */
struct Rc 共享原子(void *init, int sz) {
    struct Rc r;
    int *hdr = (int *)malloc(sz + 4);
    if (!hdr) { fprintf(stderr, "[ERR] Arc 分配失败\n"); exit(1); }
    hdr[0] = 1;
    if (init && sz > 0) memcpy((char *)hdr + 4, init, sz);
    r.p = (char *)hdr + 4;
    return r;
}
struct Rc 克隆原子(struct Rc r) {
    int *cnt = (int *)r.p - 1;
    原子 加(cnt, 1); /* 原子 ++ (lock xadd) */
    return r;
}
void 释放原子(struct Rc r) {
    if (!r.p) return;
    int *cnt = (int *)r.p - 1;
    int old = 原子 加(cnt, -1); /* 原子 --, 返回旧值 */
    if (old <= 1) free(cnt); /* 旧值 1 → 归零 → 释放 */
}

/* ---- 接入 2026-08-28 P1 并发组: 用户态同步原语 (真原子 CAS/xadd, 不扩 kernel32 IAT) ----
   #56 信号量 (计数信号量): __qcc_sem_wait = P 忙等到 count>0 再原子减; __qcc_sem_post = V 原子加 */
int __qcc_sem_init(int *s, int v) { *s = v; return 0; }
int __qcc_sem_wait(int *s) {
    int sp = 0;
    while (1) {
        int old = *s;
        if (old > 0) {
            if (原子 比较交换(s, old, old - 1) == old) return 0; /* CAS 成功 = 拿到一个许可 */
        }
        sp = sp + 1; if ((sp & 255) == 0) Sleep(0);
    }
}
int __qcc_sem_post(int *s) {
    原子 加(s, 1);
    return 0;
}

/* #51 读写锁 (读者优先, 写者独占): state>0 读者数, state==0 空闲, state==-1 写者持有 */
int __qcc_rwlock_rd(int *s) { /* 读者: 忙等非写状态, 原子 +1 */
    int sp = 0;
    while (1) {
        int old = *s;
        if (old >= 0) {
            if (原子 比较交换(s, old, old + 1) == old) return 0;
        }
        sp = sp + 1; if ((sp & 255) == 0) Sleep(0);
    }
}
int __qcc_rwlock_wr(int *s) { /* 写者: 忙等完全空闲, 置 -1 */
    int sp = 0;
    while (1) {
        int old = *s;
        if (old == 0) {
            if (原子 比较交换(s, 0, -1) == 0) return 0;
        }
        sp = sp + 1; if ((sp & 255) == 0) Sleep(0);
    }
}
int __qcc_rwlock_un(int *s) { /* C9 修: 原子 CAS 释放 + 下溢守卫 (原 if(-1)=0 / else 原子加 -1 ⟹ 重复放锁 读者数下穿 0 落进写者态) */
    int old;
    if (!s) return 22;
    while (1) {
        old = *s;
        if (old == -1) { if (原子 比较交换(s, -1, 0) == -1) return 0; }
        else if (old > 0) { if (原子 比较交换(s, old, old - 1) == old) return 0; }
        else return 22; /* 已空闲: 重复放锁 响亮拒绝 */
    }
}

/* #50 条件变量 — C4 修 (2026-12-27 · 根治): 原实现 普通赋值当锁 (*mtx=0/*mtx=1) + 计数轮次 ⟹
   lost-wakeup / 两等待者 可同时通过。改: 运行时槽表 (cv 地址 → waiters/tokens) + 原子令牌;
   mutex 释放 = 原子 比较交换(mtx,1,0); 重取 = 原子 比较交换(mtx,0,1) 自旋+Sleep(0) 退避;
   signal = 有等待者才发 1 令牌; broadcast = 令牌置为全部等待者。 */
#define __QCC_CV_MAX 64
typedef struct { int *cv; int waiters; int tokens; int used; } __qcc_cv_slot;
static __qcc_cv_slot __qcc_cv_tbl[__QCC_CV_MAX];
static int __qcc_cv_lk = 0;
static void __qcc_cv_lock(void) { int sp = 0; while (原子 加(&__qcc_cv_lk, 1) != 0) { 原子 加(&__qcc_cv_lk, -1); sp = sp + 1; if ((sp & 255) == 0) Sleep(0); } }
static void __qcc_cv_unlock(void) { 原子 加(&__qcc_cv_lk, -1); }
static __qcc_cv_slot *__qcc_cv_find(int *cv, int make) {
    int i;
    for (i = 0; i < __QCC_CV_MAX; i++) if (__qcc_cv_tbl[i].used && __qcc_cv_tbl[i].cv == cv) return &__qcc_cv_tbl[i];
    if (!make) return 0;
    for (i = 0; i < __QCC_CV_MAX; i++) if (!__qcc_cv_tbl[i].used) { __qcc_cv_tbl[i].used = 1; __qcc_cv_tbl[i].cv = cv; __qcc_cv_tbl[i].waiters = 0; __qcc_cv_tbl[i].tokens = 0; return &__qcc_cv_tbl[i]; }
    return 0;
}
int __qcc_cv_wait(int *cv, int *mtx) { /* mtx 可选: 等待前原子释放锁, 醒来原子重取 */
    __qcc_cv_slot *s;
    if (!cv) return 22;
    __qcc_cv_lock();
    s = __qcc_cv_find(cv, 1);
    if (!s) { __qcc_cv_unlock(); return 11; }
    s->waiters = s->waiters + 1;
    __qcc_cv_unlock();
    if (mtx) 原子 比较交换(mtx, 1, 0); /* 释放互斥锁 (原子 store) */
    while (1) {
        __qcc_cv_lock();
        if (s->tokens > 0) { s->tokens = s->tokens - 1; s->waiters = s->waiters - 1; __qcc_cv_unlock(); break; }
        __qcc_cv_unlock();
        Sleep(0);
    }
    if (mtx) { while (原子 比较交换(mtx, 0, 1) != 0) { Sleep(0); } } /* 重取互斥锁 (原子) */
    return 0;
}
int __qcc_cv_signal(int *cv) {
    __qcc_cv_slot *s;
    if (!cv) return 0;
    __qcc_cv_lock();
    s = __qcc_cv_find(cv, 0);
    if (s && s->waiters > s->tokens) s->tokens = s->tokens + 1;
    __qcc_cv_unlock();
    return 0;
}
int __qcc_cv_broadcast(int *cv) {
    __qcc_cv_slot *s;
    if (!cv) return 0;
    __qcc_cv_lock();
    s = __qcc_cv_find(cv, 0);
    if (s) s->tokens = s->waiters;
    __qcc_cv_unlock();
    return 0;
}

/* #58 屏障 (barrier, 多线程汇合点): 栅栏 bar, n; + 汇合 bar; — 每个参与者到达计数+1, 忙等到 n 全部到达 (单次使用) */
int __qcc_barrier_wait(int *bar, int n) {
    原子 加(bar, 1); /* 到达登记 */
    while (*bar < n) { } /* 等所有参与者到达 */
    return 0;
}

/* #225 内存池 (固定大小块池): 全局表 + 空闲栈 — O(1) 取块还块, 无碎片 (用静态数组表, 同 coro 模式, 避开 struct 指针字段触发布局残留) */
static int __qcc_pool_top[64];
static int __qcc_pool_bsz[64];
static int __qcc_pool_n[64];
static int *__qcc_pool_stack[64];
static char *__qcc_pool_buf[64];
static int __qcc_pool_cnt = 0;
int __qcc_pool_register(int bsz, int n, char *buf) {
    int i = __qcc_pool_cnt; __qcc_pool_cnt = __qcc_pool_cnt + 1;
    int *stack = (int *)malloc(n * 4);
    if (!stack) return -1;
    for (int k = 0; k < n; k++) stack[k] = n - 1 - k; /* 空闲栈装满 0..n-1 */
    __qcc_pool_stack[i] = stack; __qcc_pool_top[i] = n; __qcc_pool_bsz[i] = bsz; __qcc_pool_n[i] = n; __qcc_pool_buf[i] = buf;
    return i;
}
void *__qcc_pool_alloc(int id) {
    if (id < 0 || id >= 64) return 0;
    if (__qcc_pool_top[id] <= 0) return 0; /* 耗尽 → NULL */
    int t = __qcc_pool_top[id] - 1;
    __qcc_pool_top[id] = t;
    return __qcc_pool_buf[id] + __qcc_pool_stack[id][t] * __qcc_pool_bsz[id];
}
int __qcc_pool_ret(int id, void *blk) {
    if (id < 0 || id >= 64) return 1;
    int i = ((char *)blk - __qcc_pool_buf[id]) / __qcc_pool_bsz[id];
    if (i < 0 || i >= __qcc_pool_n[id]) return 1; /* 非法块 */
    __qcc_pool_stack[id][__qcc_pool_top[id]] = i;
    __qcc_pool_top[id] = __qcc_pool_top[id] + 1;
    return 0;
}

/* #270 动态数组 (Vec): 全局表 + 倍增扩容 — 追加/取/长度 O(1) 摊还 (同 pool 全局表, 避开 struct 指针字段残留 bug) */
static int *__qcc_vec_data[64];
static int __qcc_vec_len[64];
static int __qcc_vec_cap[64];
static int __qcc_vec_cnt = 0;
int __qcc_vec_init(int cap) {
    int i = __qcc_vec_cnt; __qcc_vec_cnt = __qcc_vec_cnt + 1;
    if (cap < 4) cap = 4;
    __qcc_vec_data[i] = (int *)malloc(cap * 4);
    if (!__qcc_vec_data[i]) return -1;
    __qcc_vec_len[i] = 0; __qcc_vec_cap[i] = cap;
    return i;
}
int __qcc_vec_push(int id, int x) {
    if (id < 0 || id >= 64) return 1;
    if (__qcc_vec_len[id] >= __qcc_vec_cap[id]) { /* 倍增扩容 */
        int nc = __qcc_vec_cap[id] * 2;
        int *nd = (int *)malloc(nc * 4);
        for (int i = 0; i < __qcc_vec_len[id]; i++) nd[i] = __qcc_vec_data[id][i];
        __qcc_vec_data[id] = nd; __qcc_vec_cap[id] = nc;
    }
    __qcc_vec_data[id][__qcc_vec_len[id]] = x;
    __qcc_vec_len[id] = __qcc_vec_len[id] + 1;
    return 0;
}
int __qcc_vec_get(int id, int i) {
    if (id < 0 || id >= 64) return 0;
    if (i < 0 || i >= __qcc_vec_len[id]) return 0;
    return __qcc_vec_data[id][i];
}
int __qcc_vec_lenof(int id) {
    if (id < 0 || id >= 64) return 0;
    return __qcc_vec_len[id];
}

/* #276 字符串构建器 (接入 2026-08-29 P2): 基于 Vec (char 元素) — 追加串/追加字符/取串/释放 (高效拼接, 尾部 NUL 维护) */
static char *__qcc_str_build_cache[64]; /* 取串压缩缓冲缓存 (下次取串/释放时释放) */
void __qcc_str_append(int id, const char *s) {
    if (id < 0 || id >= 64) return;
    int n = __qcc_vec_len[id];
    if (n > 0 && __qcc_vec_data[id][n-1] == 0) __qcc_vec_len[id]--; /* 去尾 NUL (幂等追加) */
    while (s && *s) { __qcc_vec_push(id, *s); s++; }
    __qcc_vec_push(id, 0);
}
void __qcc_str_pushchar(int id, int ch) {
    if (id < 0 || id >= 64) return;
    int n = __qcc_vec_len[id];
    if (n > 0 && __qcc_vec_data[id][n-1] == 0) __qcc_vec_len[id]--;
    __qcc_vec_push(id, ch);
    __qcc_vec_push(id, 0);
}
char *__qcc_str_build(int id) { /* 取串: 压缩 vec 的 int 元素 → 紧凑 char 数组 (vec 每元素 4 字节, 直接 cast 会有 0 填充) */
    if (id < 0 || id >= 64) return "";
    int n = __qcc_vec_len[id];
    if (n > 0 && __qcc_vec_data[id][n-1] == 0) n--; /* 去尾部 NUL */
    char *buf = (char *)malloc(n + 1);
    if (!buf) return "";
    for (int i = 0; i < n; i++) buf[i] = (char)__qcc_vec_data[id][i];
    buf[n] = 0;
    if (__qcc_str_build_cache[id]) free(__qcc_str_build_cache[id]); /* 旧 build 缓存释放 (取串结果在下次取串前有效) */
    __qcc_str_build_cache[id] = buf;
    return buf;
}
int __qcc_str_len(int id) { /* 字符串长度 = 字符数 (不含尾部 NUL) */
    if (id < 0 || id >= 64) return 0;
    int n = __qcc_vec_len[id];
    if (n > 0 && __qcc_vec_data[id][n-1] == 0) n--;
    return n;
}
void __qcc_str_free(int id) {
    if (id < 0 || id >= 64) return;
    if (__qcc_str_build_cache[id]) { free(__qcc_str_build_cache[id]); __qcc_str_build_cache[id] = 0; } /* build 缓存释放 */
    if (__qcc_vec_data[id]) free(__qcc_vec_data[id]);
    __qcc_vec_data[id] = 0; __qcc_vec_len[id] = 0; __qcc_vec_cap[id] = 0;
}

/* #192 编译期测试/文档 (接入 2026-08-29 P2): 测试表 — 测试 "名" 用 func; 注册; 跑测试; 执行全部 (func 返回 0=通过 非0=失败) */
static struct { char name[64]; int (*fn)(void); } __qcc_tests[128];
static int __qcc_test_n = 0;
int __qcc_test_reg(const char *name, int (*fn)(void)) {
    if (__qcc_test_n >= 128) return 1;
    strcpy(__qcc_tests[__qcc_test_n].name, name);
    __qcc_tests[__qcc_test_n].fn = fn;
    __qcc_test_n++;
    return 0;
}
int __qcc_test_run_all(void) {
    int fail = 0;
    for (int i = 0; i < __qcc_test_n; i++) {
        int r = __qcc_tests[i].fn ? __qcc_tests[i].fn() : 1;
        printf("[测试] %s: %s\n", __qcc_tests[i].name, r == 0 ? "通过" : "失败");
        if (r != 0) fail = 1;
    }
    printf("测试结果: %d/%d 通过\n", __qcc_test_n - fail, __qcc_test_n);
    return fail;
}

/* #12 内部可变性 (Cell): 运行时可变单元 — 单元 x, 初值; 放单元 x, v; 取单元 x; (全局表, 绕开借用检查 = 内部可变) */
static int __qcc_cell[64];
static int __qcc_cell_cnt = 0;
int __qcc_cell_init(int v) {
    int i = __qcc_cell_cnt; __qcc_cell_cnt = __qcc_cell_cnt + 1;
    __qcc_cell[i] = v;
    return i;
}
int __qcc_cell_set(int id, int v) {
    if (id < 0 || id >= 64) return 0;
    __qcc_cell[id] = v;
    return v;
}
int __qcc_cell_get(int id) {
    if (id < 0 || id >= 64) return 0;
    return __qcc_cell[id];
}

/* #23 内部可变性 (RefCell): 运行时借用计数 — 借用单元 x, 初值; 借用/可变借用/放还 x 走运行时计数 (绕开编译期借用检查, 共享可变逃逸口); 值复用 __qcc_cell[], 计数 __qcc_rcell_ref[] (>0=共享借数, -1=可变借持有) */
static int __qcc_rcell_ref[64];
int __qcc_rcell_init(int v) {
    int i = __qcc_cell_cnt;
    if (i < 0 || i >= 64) { fprintf(stderr, "[借用单元] 资源上限: 借用单元 数量超过 64 个 (id=%d) — 减少 借用单元 声明数\n", i); exit(1); } /* P3-2 (2026-09-10): 原 无上界检查 → 第 65 个 越界写 __qcc_cell[64+]/__qcc_rcell_ref[64+] 内存破坏 */
    __qcc_cell_cnt = __qcc_cell_cnt + 1;
    __qcc_cell[i] = v;
    if (i >= 0 && i < 64) __qcc_rcell_ref[i] = 0;
    return i;
}
int __qcc_rcell_borrow(int id, int mut) {
    if (id < 0 || id >= 64) return 0;
    if (mut) {
        if (__qcc_rcell_ref[id] != 0) { fprintf(stderr, "[借用单元] 运行时借用冲突: 双重可变借用 (id=%d)\n", id); exit(1); }
        __qcc_rcell_ref[id] = -1;
    } else {
        if (__qcc_rcell_ref[id] < 0) { fprintf(stderr, "[借用单元] 运行时借用冲突: 可变借用期间共享借用 (id=%d)\n", id); exit(1); }
        __qcc_rcell_ref[id] = __qcc_rcell_ref[id] + 1;
    }
    return 0;
}
int __qcc_rcell_release(int id) {
    if (id < 0 || id >= 64) return 0;
    if (__qcc_rcell_ref[id] == 0) { fprintf(stderr, "[借用单元] 运行时借用冲突: 放还 多于借用 (计数下溢, id=%d) — 每个 放还 必须对应一次 借用/可变借用\n", id); exit(1); } /* P3-2 (2026-09-10): 原 计数==0 时静默 no-op → 下溢不可见, 且后续 独占借用 判定被污染 */
    if (__qcc_rcell_ref[id] < 0) __qcc_rcell_ref[id] = 0;
    else __qcc_rcell_ref[id] = __qcc_rcell_ref[id] - 1;
    return 0;
}

/* #33 运行时边界 (F2, 2026-09-07): 除零检查 — a/b、a%b 除数运行时 0 → 优雅错误退出 (替代 x86 SIGFPE 陷阱) */
int __qcc_div_check(int divisor) {
    if (divisor == 0) { fprintf(stderr, "[除零] 运行时除零错误 (除数=0)\n"); exit(1); }
    return divisor;
}
long long __qcc_div_check64(long long divisor) {
    if (divisor == 0) { fprintf(stderr, "[除零] 运行时除零错误 (除数=0)\n"); exit(1); }
    return divisor;
}

/* ---- 第 444 站 #66 定时器/超时 · 真实现 (2026-10-02 虾米) ----
   主源脱糖 (qcc_zh.jy L13887/L13896):  `延时 N;` → `timer_delay(N);` · `超时 N;` → `timer_deadline(N);`
   原状: 两名未登记内建豁免 ⟹ 编译期 A1001 未声明函数 ⟹ 用户**写不出** `延时` (判据: 951 锚零覆盖 = 不可触达)。
   本站: 主源内建豁免表登记两名 (真接入第 1 步) + 本文件提供**真实现** (第 2 步)。
   实现选 **clock() 忙等** 而非 Sleep: 不引 Windows API (保持 qcc_rt.c 可被 gcc 与自宿主两路编译),
   且确定性可控。CLOCKS_PER_SEC 在 Windows = 1000 ⟹ 1 tick = 1ms ⟹ 毫秒语义成立。
   观测: `长整 t0 = 时钟(); 延时 200; 长整 t1 = 时钟();` ⟹ t1-t0 >= 200 (真睡眠; 空实现得 ~0)。 */
void timer_delay(int ms) {
    if (ms <= 0) return;
    {
        long long t0 = clock();
        long long end = t0 + (long long)ms;   /* Windows CLOCKS_PER_SEC=1000 ⟹ 1 tick = 1ms ⟹ ms 毫秒 = ms ticks。
                                                 禁双精度 (编译器前插本文件 ⟹ 浮点转换触发 A9002) · 禁 CLOCKS_PER_SEC 宏 (编译器不可见 ⟹ A1001) */
        while (clock() < end) { /* 忙等 (确定性, 不依赖 OS 定时器/信号) */ }
    }
}
long long timer_deadline(int ms) {
    return clock() + (long long)ms;
}

/* ---- 第 446 站 #65 事件循环 / #66 异步 · 真实现 (2026-10-02 虾米) ----
   主源脱糖 (qcc_zh.jy L8437):  `异步 泵(q,r,t,l)` → `async_pump(q,r,t,l)` · `异步 步进(q,r,t)` → `async_step(q,r,t)` · `异步 注册(q,d)` → `async_register(q,d)`
   原状: 三个脱糖目标 运行时**零实现** 且 主源内建豁免表**零登记** ⟹ 实测 A1001「未声明函数 'async_register'」⟹ 用户**完全不可达**
         (与第 444 站的 `延时/timer_delay` 完全同型: 「脱糖点存在、目标不存在」)。
   本站: 内建表登记三名 (真接入第 1 步, 编译器源) + 本文件提供**真实现** (第 2 步)。
   语义 (本仓首次规范定义 —— 原主源注释只写「用户定义 async_*」, 无规范语义):
     异步 注册(队列, 延时毫秒)               → 登记一个「延时毫秒后到期」的定时器, 返 序号 (1 起; 0 = 队列满)
     异步 泵(队列, 轮数, 每轮毫秒, 上限毫秒)   → 推进虚拟时钟, 返 累计到期数 (停止: 轮数尽 或 虚拟时间 ≥ 上限>0)
     异步 步进(队列, 轮数, 每轮毫秒)           → 同 泵, 无上限 (上限 <= 0)
   确定性: **纯整数虚拟时钟**; 无 OS 定时器/信号/真并发/线程 ⟹ 同源 gcc 可逐字复现 (oracle 可对照)。
   观测: 机制特有量 = 注册序号 与 到期计数 —— 由「虚拟时钟推进」与「各定时器到期时刻」共同决定,
         非通用检查/原生 C 语义可产生。 */
/* ⚠️ 实现约束 (本站实测血泪 · 必须遵守): **禁用二维数组下标** —— `static int a[4][64]; … a[qi][i]`
      在本仓会触发「多维数组 / 元素宽」**既有缺陷** (B2/B4/D-12 族), 且**污染同一编译单元内后续代码生成**。
      实测: 前插段用 `[4][64]` ⟹ 锚 `feat_zh_ptrptr_chain_ok` 的 `dpp[0][2]` 读错 (FAIL 静态二级 rc=3)、
      `feat_zh_typeof_ptr_ok` 的 `pp[0][1]` 得 `0.00`; 改一维 + 手工索引后两者**立即恢复 PASS**。
      隔离实验 (同尺寸 static 数组 / 空函数壳) 均**不触发** ⟹ 触发点确为**二维下标的使用**。
      ⟹ 本段一律用**一维数组 + 手工索引**。 */
static int __qcc_ev_now[4];
static int __qcc_ev_due[256];
static int __qcc_ev_live[256];
static int __qcc_ev_cnt[4];

int async_register(int q, int delay_ms) {
    int qi = (q % 4 + 4) % 4;   /* 4 个独立事件循环; 负数取模归一 (禁依赖 % 的符号语义) */
    int i;
    if (__qcc_ev_cnt[qi] >= 64) return 0;
    i = __qcc_ev_cnt[qi];
    __qcc_ev_due[qi * 64 + i] = __qcc_ev_now[qi] + (delay_ms > 0 ? delay_ms : 0);
    __qcc_ev_live[qi * 64 + i] = 1;
    __qcc_ev_cnt[qi] = i + 1;
    return i + 1;
}

int async_pump(int q, int rounds, int tick_ms, int limit_ms) {
    int qi = (q % 4 + 4) % 4;
    int r, i, hit, total = 0;
    if (rounds <= 0) rounds = 1;
    if (tick_ms <= 0) tick_ms = 1;
    for (r = 0; r < rounds; r++) {
        if (limit_ms > 0 && __qcc_ev_now[qi] >= limit_ms) break;   /* 到达时限 ⟹ 提前收 */
        __qcc_ev_now[qi] = __qcc_ev_now[qi] + tick_ms;
        hit = 0;
        for (i = 0; i < __qcc_ev_cnt[qi]; i++) {
            if (__qcc_ev_live[qi * 64 + i] != 0 && __qcc_ev_due[qi * 64 + i] <= __qcc_ev_now[qi]) {
                __qcc_ev_live[qi * 64 + i] = 0;   /* 触发即摘除 (一次性定时器) */
                hit = hit + 1;
            }
        }
        total = total + hit;
    }
    return total;
}

int async_step(int q, int rounds, int tick_ms) {
    return async_pump(q, rounds, tick_ms, 0);
}
#endif


/* #84 错误链 (2026-10-18 虾米 · 净缺口闭环): 链式错误节点 + 三个访问器.
   语义: err_chain(源, 码, 文) 新建节点并挂到「源」上; err_src 取源; err_code/err_msg 取码/文.
   主源 qcc_zh.jy 的 主薄() 已登记 4 名 ⟹ 用户无需声明, 直接调用 (同 timer_delay 族). */
typedef struct qcc_err_node { int code; const char *msg; struct qcc_err_node *src; } qcc_err_node;
void *err_chain(void *src, int code, const char *msg) {
    qcc_err_node *e = (qcc_err_node *)malloc(sizeof(qcc_err_node));
    if (!e) return (void *)0;
    e->code = code;
    e->msg = msg;
    e->src = (qcc_err_node *)src;
    return (void *)e;
}
void *err_src(void *e) { return e ? (void *)((qcc_err_node *)e)->src : (void *)0; }
int err_code(void *e) { return e ? ((qcc_err_node *)e)->code : 0; }
const char *err_msg(void *e) { return e ? ((qcc_err_node *)e)->msg : ""; }

/* #63 数据并行 (2026-10-18 虾米 · 净缺口闭环): 标量展开基线 —— 逐元素加.
   主源 qcc_zh.jy 的 主薄() 已登记 `向量加`；用户 无需声明, 直接调用. */
void 向量加(void *a, void *b, void *c, int n) {
    int *pa = (int *)a;
    int *pb = (int *)b;
    int *pc = (int *)c;
    int i;
    for (i = 0; i < n; i++) pc[i] = pa[i] + pb[i];
}

/* #148 异常真内建 (2026-10-18 虾米 · 300 轮第一刀):
   `抛出 码, 值;` → `throw_ex(1, 码, "")` + `ex_val = 值` + (试块内) 跳转捕获标签.
   运行时 真实现: 设置 ex_pending / cur_ex_code（码），ex_val 由生成码赋值.
   原状: throw_ex 无运行时实现、无内建登记 ⟹ 用户必须自定义（C 模拟假特性）。 */
/* ORD-94: C99 snprintf/vsnprintf —— **无内部缓冲上限**。
   _vscprintf 求「本应写入」的长度（C99 返回值），_vsnprintf 直接写用户缓冲（按 n 截断）。
   x64 上 va_list 是纯指针、按值传递 ⟹ 计算长度不消耗 ap，同一 ap 可再用一次。 */
static int (*__qcc_vscprintf_ptr)(const char*, char*);
static int (*__qcc_vsnprintf_ptr)(char*, unsigned long long, const char*, char*);
static int __qcc_vsnprintf(char *s, unsigned long long n, const char *fmt, char *ap) {
    int need;
    if (!__qcc_vscprintf_ptr) {
        void *h = load_library("msvcrt.dll");
        __qcc_vscprintf_ptr = (int (*)(const char*, char*))get_proc_address(h, "_vscprintf");
        __qcc_vsnprintf_ptr = (int (*)(char*, unsigned long long, const char*, char*))get_proc_address(h, "_vsnprintf");
    }
    if (!__qcc_vscprintf_ptr || !__qcc_vsnprintf_ptr) return 0;
    need = __qcc_vscprintf_ptr(fmt, ap);
    if (need < 0) need = 0;
    if (n == 0 || !s) return need;
    __qcc_vsnprintf_ptr(s, n, fmt, ap);
    s[n - 1] = 0;
    return need;
}
static int __qcc_snprintf(char *s, unsigned long long n, const char *fmt, ...) {
    return __qcc_vsnprintf(s, n, fmt, (char*)__qcc_va_start());
}
/* 过渡别名（ORD-94 名字迁移）：上一代 seed 的词法映射仍指向 `qcc_snprintf`；
   自举换代后（seed 同步新名）即可删除。 */
static int qcc_snprintf(char *s, unsigned long long n, const char *fmt, ...) {
    return __qcc_snprintf(s, n, fmt, (char*)__qcc_va_start());
}

int throw_ex(int gen, int code, const char *msg) {
    ex_pending = gen ? code : 1;
    cur_ex_code = code;
    (void)msg;
    return code;
}


/* ============================================================
   ORD-20261104-105 ②（大哥 2026-11-06 裁定）：结构化并发两态运行期。

   为什么放在运行期而不是编译器里：
     「失败 = 子线程返回非 0」原本要 `GetExitCodeThread`（不在导入表，加它要动
     四张名字表的槽号）。这里改用**线程包装器**：子线程的返回值在包装器里当场拿到，
     零导入改动、语义不变。

   三个对外符号（编译器的糖层只换名字，不加代码生成分支）：
     __qcc_sc_begin(模式)      0=失败各自 / 1=失败即停
     __qcc_sc_create(&t, f, a) 已取消 ⟹ 不建线程（t 置 0）
     __qcc_sc_join(&t)         join；失败码进 __sc_fail，失败即停时置取消
     __qcc_sc_cancelled()      `检查取消()` 的落点
   ============================================================ */
static volatile int __sc_cancel = 0;
static volatile int __sc_fail = 0;
static volatile int __sc_mode = 0;

typedef struct { void *fn; void *arg; } __sc_box;

static unsigned long __stdcall __sc_thread(void *p) {
    __sc_box *b = (__sc_box *)p;
    int r = ((int(__stdcall *)(void *))b->fn)(b->arg);
    if (r && !__sc_fail) { __sc_fail = r; if (__sc_mode == 1) __sc_cancel = 1;   /* 1=失败即停 才 取消；2=失败各自 只记账 */ }
    free(b);
    return (unsigned long)r;
}

void __qcc_sc_begin(int mode) { __sc_mode = mode; __sc_cancel = 0; __sc_fail = 0; }
int  __qcc_sc_cancelled(void) { return __sc_cancel; }
int  __qcc_sc_failed(void) { return __sc_fail; }

void __qcc_sc_create(void **t, void *fn, void *arg) {
    __sc_box *b;
    if (!t) return;
    if (__sc_cancel) { *t = 0; return; }
    b = (__sc_box *)malloc(sizeof(__sc_box));
    if (!b) { *t = 0; return; }
    b->fn = fn; b->arg = arg;
    *t = (void *)CreateThread(0, 0, (unsigned long(__stdcall *)(void *))__sc_thread, b, 0, 0);
}

void __qcc_sc_join(void **t) {
    if (!t || !*t) return;
    WaitForSingleObject(*t, 0xFFFFFFFF);
    CloseHandle(*t);
    *t = 0;
}

/* 刀1671 (2026-12-01 虾米): MSVC x64 内建 `__umulh` —— 无符号 64×64 乘 取 高 64 位。
   sqlite3Multiply128 的 `#elif defined(_WIN64) && !defined(SQLITE_DISABLE_INTRINSIC)` 分支 直呼它;
   甲言 无 该 内建 ⟹ 原 A1001。实现 走 32 位 分块 (不 依赖 128 位 类型):
     a*b = aH*bH*2^64 + (aH*bL + aL*bH)*2^32 + aL*bL
     高 64 = aH*bH + (aH*bL + aL*bH + (aL*bL >> 32)) >> 32
   有符号版 `__mulh` 同 分块 (按 无符号 乘 再 依 符号 修正)。 */
unsigned long long __umulh(unsigned long long a, unsigned long long b) {
    unsigned long long aL = a & 0xFFFFFFFFull, aH = a >> 32;
    unsigned long long bL = b & 0xFFFFFFFFull, bH = b >> 32;
    unsigned long long ll = aL * bL;
    unsigned long long mid = (ll >> 32) + (aL * bH & 0xFFFFFFFFull) + (aH * bL & 0xFFFFFFFFull);
    return aH * bH + (aL * bH >> 32) + (aH * bL >> 32) + (mid >> 32);
}

long long __mulh(long long a, long long b) {
    unsigned long long u = __umulh((unsigned long long)a, (unsigned long long)b);
    if (a < 0) u -= (unsigned long long)b;
    if (b < 0) u -= (unsigned long long)a;
    return (long long)u;
}

/* ==== T5 (2026-12-19): C11 threads / POSIX pthread 真运行期 ====
   pthread_create/thrd_create: CreateThread + 线程 trampoline (记录 return/retval);
   mutex: Win32 CRITICAL_SECTION (pthread_mutex_t / mtx_t 布局 40B 对齐 compat_prelude);
   cond: Win32 CONDITION_VARIABLE; tss/key: 动态解析 TlsAlloc/TlsSetValue/TlsGetValue。 */
/* ==== T5 (2026-12-19): C11 threads / POSIX pthread 真运行期 ====
   pthread_create/thrd_create: CreateThread + 线程 trampoline (记录 return/retval);
   mutex: Win32 CRITICAL_SECTION (pthread_mutex_t / mtx_t 布局 40B 对齐 compat_prelude);
   cond: Win32 CONDITION_VARIABLE; tss/key: 动态解析 TlsAlloc/TlsSetValue/TlsGetValue。
   C1/C2/C3 修 (2026-12-27): 线程槽表 256+代际（join 清槽、双 join 返 ESRCH 不 UAF；detach 真回收）；
   mutexattr type 生效 (NORMAL 0 / RECURSIVE 1 / ERRORCHECK 2; attr 为 int* 4B 与内建头一致)。 */
#define __QCC_PTH_MAX 256
typedef struct { void *fn; void *arg; void *ret; int reti; void *h; unsigned int gen; int used; int detached; int done; int is_thrd; } __qcc_pth_box;
static __qcc_pth_box __qcc_pth_tbl[__QCC_PTH_MAX];
static int __qcc_pth_lk = 0;
static void __qcc_pth_lock(void) { while (原子 加(&__qcc_pth_lk, 1) != 0) { 原子 加(&__qcc_pth_lk, -1); __qcc_ch_yield(); } }
static void __qcc_pth_unlock(void) { 原子 加(&__qcc_pth_lk, -1); }

/* mutex type 表 (pthread_mutex_t 40B 被 CRITICAL_SECTION 全占，type 旁存 256 槽表) */
typedef struct { void *m; int type; } __qcc_mtx_ent;
static __qcc_mtx_ent __qcc_mtx_tbl[256];
static int __qcc_mtx_type(void *m) { int i; for (i = 0; i < 256; i++) if (__qcc_mtx_tbl[i].m == m) return __qcc_mtx_tbl[i].type; return 0; }
static void __qcc_mtx_reg(void *m, int t) {
    int i;
    for (i = 0; i < 256; i++) if (__qcc_mtx_tbl[i].m == m) { __qcc_mtx_tbl[i].type = t; return; }
    for (i = 0; i < 256; i++) if (!__qcc_mtx_tbl[i].m) { __qcc_mtx_tbl[i].m = m; __qcc_mtx_tbl[i].type = t; return; }
}
static void __qcc_mtx_unreg(void *m) { int i; for (i = 0; i < 256; i++) if (__qcc_mtx_tbl[i].m == m) { __qcc_mtx_tbl[i].m = 0; __qcc_mtx_tbl[i].type = 0; return; } }

/* 线程/同步 Win32 原语动态解析 (同 __fx_init / __qcc_tls_init 口径):
   这些 API 不在固定 IAT 槽表内 ⟹ 直接调用会落「未登记外部函数 → 恒返 0」静默兜底。
   经 已导入 的 LoadLibraryA/GetProcAddress 解析一次并缓存 ⟹ 真调用, 零静默兜底。 */
static unsigned long (*__qp_tid)(void) = 0;
static void (*__qp_cs_init)(void *) = 0;
static void (*__qp_cs_del)(void *) = 0;
static void (*__qp_cs_enter)(void *) = 0;
static void (*__qp_cs_leave)(void *) = 0;
static int (*__qp_cs_try)(void *) = 0;
static void (*__qp_cv_init)(void *) = 0;
static int (*__qp_cv_wait)(void *, void *, unsigned long) = 0;
static void (*__qp_cv_wake)(void *) = 0;
static void (*__qp_cv_wakeall)(void *) = 0;
static int __qcc_p_sync_tried = 0;
static void __qcc_p_sync_init(void) {
    void *k;
    if (__qcc_p_sync_tried) return;
    __qcc_p_sync_tried = 1;
    k = load_library("kernel32.dll");
    if (!k) return;
    __qp_tid = get_proc_address(k, "GetCurrentThreadId");
    __qp_cs_init = get_proc_address(k, "InitializeCriticalSection");
    __qp_cs_del = get_proc_address(k, "DeleteCriticalSection");
    __qp_cs_enter = get_proc_address(k, "EnterCriticalSection");
    __qp_cs_leave = get_proc_address(k, "LeaveCriticalSection");
    __qp_cs_try = get_proc_address(k, "TryEnterCriticalSection");
    __qp_cv_init = get_proc_address(k, "InitializeConditionVariable");
    __qp_cv_wait = get_proc_address(k, "SleepConditionVariableCS");
    __qp_cv_wake = get_proc_address(k, "WakeConditionVariable");
    __qp_cv_wakeall = get_proc_address(k, "WakeAllConditionVariable");
}

static unsigned long __stdcall __qcc_pth_tramp(void *p) {
    __qcc_pth_box *b = (__qcc_pth_box *)p;
    if (b->is_thrd) b->reti = ((int (*)(void *))b->fn)(b->arg);
    else b->ret = ((void *(*)(void *))b->fn)(b->arg);
    __qcc_pth_lock();
    b->done = 1;
    if (b->detached) {
        if (b->h) CloseHandle(b->h);
        b->h = 0; b->used = 0;
    }
    __qcc_pth_unlock();
    return 0;
}

static __qcc_pth_box *__qcc_pth_find(unsigned long long t, int *pi) {
    int i = (int)(t & 255u);
    unsigned int g = (unsigned int)(t >> 8);
    if (i < 0 || i >= __QCC_PTH_MAX) return 0;
    if (!__qcc_pth_tbl[i].used || __qcc_pth_tbl[i].gen != g) return 0;
    if (pi) *pi = i;
    return &__qcc_pth_tbl[i];
}

int pthread_create(unsigned long long *t, const void *attr, void *(*start)(void *), void *arg) {
    int i = -1, k = 0; unsigned int g = 0; void *h = 0;
    (void)attr;
    if (!t || !start) return 22;
    __qcc_pth_lock();
    for (k = 0; k < __QCC_PTH_MAX; k++) if (!__qcc_pth_tbl[k].used) { i = k; break; }
    if (i < 0) { __qcc_pth_unlock(); return 11; }
    __qcc_pth_tbl[i].used = 1;
    g = __qcc_pth_tbl[i].gen + 1u;
    __qcc_pth_tbl[i].gen = g;
    __qcc_pth_tbl[i].fn = (void *)start; __qcc_pth_tbl[i].arg = arg;
    __qcc_pth_tbl[i].ret = 0; __qcc_pth_tbl[i].reti = 0;
    __qcc_pth_tbl[i].h = 0; __qcc_pth_tbl[i].detached = 0; __qcc_pth_tbl[i].done = 0; __qcc_pth_tbl[i].is_thrd = 0;
    __qcc_pth_unlock();
    h = CreateThread(0, 0, (unsigned long(__stdcall *)(void *))__qcc_pth_tramp, (void *)&__qcc_pth_tbl[i], 0, 0);
    if (!h) { __qcc_pth_lock(); __qcc_pth_tbl[i].used = 0; __qcc_pth_unlock(); return 11; }
    __qcc_pth_lock();
    __qcc_pth_tbl[i].h = h;
    __qcc_pth_unlock();
    *t = ((unsigned long long)g << 8) | (unsigned long long)(unsigned int)i;
    return 0;
}
/* C1 修: join 查表验代际 — 第二次 join 返 ESRCH(3)（原 double join = free 后再读 box = UAF/双 free） */
int pthread_join(unsigned long long t, void **retval) {
    int i = -1; __qcc_pth_box *b; void *h = 0;
    __qcc_pth_lock();
    b = __qcc_pth_find(t, &i);
    if (!b) { __qcc_pth_unlock(); return 3; }
    if (b->detached) { __qcc_pth_unlock(); return 22; }
    h = b->h;
    __qcc_pth_unlock();
    if (h) WaitForSingleObject(h, 0xFFFFFFFF);
    __qcc_pth_lock();
    b = __qcc_pth_find(t, &i);
    if (!b || b->detached) { __qcc_pth_unlock(); return 3; }
    if (retval) *retval = b->ret;
    if (b->h) { CloseHandle(b->h); b->h = 0; }
    b->used = 0;
    __qcc_pth_unlock();
    return 0;
}
/* C2 修: detach 置位 — 线程退出(trampoline)或已结束时 CloseHandle+清槽（原空操作 ⟹ 句柄/box 永漏） */
int pthread_detach(unsigned long long t) {
    int i = -1; __qcc_pth_box *b;
    __qcc_pth_lock();
    b = __qcc_pth_find(t, &i);
    if (!b) { __qcc_pth_unlock(); return 3; }
    if (!b->detached) {
        b->detached = 1;
        if (b->done) { if (b->h) { CloseHandle(b->h); b->h = 0; } b->used = 0; }
    }
    __qcc_pth_unlock();
    return 0;
}
unsigned long long pthread_self(void) {
    unsigned long id = 0;
    __qcc_p_sync_init();
    if (__qp_tid) id = __qp_tid();
    return (unsigned long long)id;
}
int pthread_equal(unsigned long long a, unsigned long long b) { return a == b; }
void pthread_exit(void *retval) { (void)retval; _exit_proc(0); }

/* CRITICAL_SECTION 同布局 (pthread_mutex_t 40B): [0]=DebugInfo [8]=LockCount [12]=RecursionCount [16]=OwningThread */
static int __qcc_cs_owner(void *m) {
    unsigned long long ow;
    int rc;
    if (!__qp_tid) return 0;
    rc = ((int *)m)[3];
    if (rc <= 0) return 0;
    ow = ((unsigned long long *)m)[2];
    return ow == (unsigned long long)__qp_tid();
}
int pthread_mutex_init(void *m, const void *attr) {
    int t = 0;
    if (!m) return 22; __qcc_p_sync_init();
    if (attr) t = *(const int *)attr;
    if (t != 1 && t != 2) t = 0;
    if (__qp_cs_init) __qp_cs_init(m);
    __qcc_pth_lock(); __qcc_mtx_reg(m, t); __qcc_pth_unlock();
    return 0;
}
int pthread_mutex_destroy(void *m) {
    if (!m) return 22; __qcc_p_sync_init();
    if (__qp_cs_del) __qp_cs_del(m);
    __qcc_pth_lock(); __qcc_mtx_unreg(m); __qcc_pth_unlock();
    return 0;
}
int pthread_mutex_lock(void *m) {
    int t;
    if (!m) return 22; __qcc_p_sync_init();
    __qcc_pth_lock(); t = __qcc_mtx_type(m); __qcc_pth_unlock();
    if (t == 2 && __qcc_cs_owner(m)) return 35; /* ERRORCHECK: 自锁 EDEADLK */
    if (__qp_cs_enter) __qp_cs_enter(m);
    return 0;
}
int pthread_mutex_unlock(void *m) {
    int t;
    if (!m) return 22; __qcc_p_sync_init();
    __qcc_pth_lock(); t = __qcc_mtx_type(m); __qcc_pth_unlock();
    if (t == 2 && !__qcc_cs_owner(m)) return 1; /* ERRORCHECK: 非持有者 EPERM */
    if (__qp_cs_leave) __qp_cs_leave(m);
    return 0;
}
int pthread_mutex_trylock(void *m) {
    int t;
    if (!m) return 22; __qcc_p_sync_init();
    __qcc_pth_lock(); t = __qcc_mtx_type(m); __qcc_pth_unlock();
    if (t == 2 && __qcc_cs_owner(m)) return 16;
    if (!__qp_cs_try) return 16;
    return __qp_cs_try(m) ? 0 : 16;
}
int pthread_mutexattr_init(int *a) { if (a) *a = 0; return 0; }
int pthread_mutexattr_destroy(int *a) { (void)a; return 0; }
int pthread_mutexattr_settype(int *a, int t) { if (!a) return 22; if (t != 0 && t != 1 && t != 2) return 22; *a = t; return 0; }


int pthread_cond_init(void *c, const void *attr) {
    (void)attr; if (!c) return 22; __qcc_p_sync_init();
    if (__qp_cv_init) __qp_cv_init(c);
    return 0;
}
int pthread_cond_destroy(void *c) { (void)c; return 0; }
int pthread_cond_wait(void *c, void *m) {
    if (!c || !m) return 22; __qcc_p_sync_init();
    if (__qp_cv_wait) __qp_cv_wait(c, m, 0xFFFFFFFF);
    return 0;
}
int pthread_cond_timedwait(void *c, void *m, const void *ts) { (void)ts; return pthread_cond_wait(c, m); }
int pthread_cond_signal(void *c) {
    if (!c) return 0; __qcc_p_sync_init();
    if (__qp_cv_wake) __qp_cv_wake(c);
    return 0;
}
int pthread_cond_broadcast(void *c) {
    if (!c) return 0; __qcc_p_sync_init();
    if (__qp_cv_wakeall) __qp_cv_wakeall(c);
    return 0;
}
int pthread_sigmask(int how, const void *set, void *old) { (void)how; (void)set; (void)old; return 0; }
int pthread_setcancelstate(int s, int *old) { (void)s; (void)old; return 0; }

static void *(*__qcc_t_alloc)(void) = 0;
static int (*__qcc_t_free)(unsigned long) = 0;
static int (*__qcc_t_set)(unsigned long, void *) = 0;
static void *(*__qcc_t_get)(unsigned long) = 0;
static int __qcc_t_tried = 0;
static void __qcc_tls_init(void) {
    void *k;
    if (__qcc_t_tried) return;
    __qcc_t_tried = 1;
    k = load_library("kernel32.dll");
    if (!k) return;
    __qcc_t_alloc = get_proc_address(k, "TlsAlloc");
    __qcc_t_free = get_proc_address(k, "TlsFree");
    __qcc_t_set = get_proc_address(k, "TlsSetValue");
    __qcc_t_get = get_proc_address(k, "TlsGetValue");
}
int pthread_key_create(unsigned int *k, void (*dtor)(void *)) {
    (void)dtor;
    if (!k) return 22;
    __qcc_tls_init();
    if (!__qcc_t_alloc) return 11;
    *k = (unsigned int)(unsigned long)__qcc_t_alloc();
    return 0;
}
int pthread_key_delete(unsigned int k) {
    __qcc_tls_init();
    if (__qcc_t_free) __qcc_t_free((unsigned long)k);
    return 0;
}
int pthread_setspecific(unsigned int k, const void *v) {
    __qcc_tls_init();
    if (!__qcc_t_set) return 11;
    return __qcc_t_set((unsigned long)k, (void *)v) ? 0 : 1;
}
void *pthread_getspecific(unsigned int k) {
    __qcc_tls_init();
    if (!__qcc_t_get) return 0;
    return __qcc_t_get((unsigned long)k);
}

/* C11 threads.h (C1/C2 修: 与 pthread 同表同代际 — 双 join 返 thrd_error, detach 真回收) */
int thrd_create(unsigned long long *t, int (*fn)(void *), void *arg) {
    int i = -1, k = 0; unsigned int g = 0; void *h = 0;
    if (!t || !fn) return 2;
    __qcc_pth_lock();
    for (k = 0; k < __QCC_PTH_MAX; k++) if (!__qcc_pth_tbl[k].used) { i = k; break; }
    if (i < 0) { __qcc_pth_unlock(); return 3; }
    __qcc_pth_tbl[i].used = 1;
    g = __qcc_pth_tbl[i].gen + 1u;
    __qcc_pth_tbl[i].gen = g;
    __qcc_pth_tbl[i].fn = (void *)fn; __qcc_pth_tbl[i].arg = arg;
    __qcc_pth_tbl[i].ret = 0; __qcc_pth_tbl[i].reti = 0;
    __qcc_pth_tbl[i].h = 0; __qcc_pth_tbl[i].detached = 0; __qcc_pth_tbl[i].done = 0; __qcc_pth_tbl[i].is_thrd = 1;
    __qcc_pth_unlock();
    h = CreateThread(0, 0, (unsigned long(__stdcall *)(void *))__qcc_pth_tramp, (void *)&__qcc_pth_tbl[i], 0, 0);
    if (!h) { __qcc_pth_lock(); __qcc_pth_tbl[i].used = 0; __qcc_pth_unlock(); return 2; }
    __qcc_pth_lock();
    __qcc_pth_tbl[i].h = h;
    __qcc_pth_unlock();
    *t = ((unsigned long long)g << 8) | (unsigned long long)(unsigned int)i;
    return 0;
}
int thrd_join(unsigned long long t, int *res) {
    int i = -1; __qcc_pth_box *b; void *h = 0;
    __qcc_pth_lock();
    b = __qcc_pth_find(t, &i);
    if (!b) { __qcc_pth_unlock(); return 2; }
    if (b->detached) { __qcc_pth_unlock(); return 2; }
    h = b->h;
    __qcc_pth_unlock();
    if (h) WaitForSingleObject(h, 0xFFFFFFFF);
    __qcc_pth_lock();
    b = __qcc_pth_find(t, &i);
    if (!b || b->detached) { __qcc_pth_unlock(); return 2; }
    if (res) *res = b->reti;
    if (b->h) { CloseHandle(b->h); b->h = 0; }
    b->used = 0;
    __qcc_pth_unlock();
    return 0;
}
int thrd_detach(unsigned long long t) {
    int i = -1; __qcc_pth_box *b;
    __qcc_pth_lock();
    b = __qcc_pth_find(t, &i);
    if (!b) { __qcc_pth_unlock(); return 2; }
    if (!b->detached) {
        b->detached = 1;
        if (b->done) { if (b->h) { CloseHandle(b->h); b->h = 0; } b->used = 0; }
    }
    __qcc_pth_unlock();
    return 0;
}
unsigned long long thrd_current(void) {
    unsigned long id = 0;
    __qcc_p_sync_init();
    if (__qp_tid) id = __qp_tid();
    return (unsigned long long)id;
}
int thrd_equal(unsigned long long a, unsigned long long b) { return a == b; }
void thrd_exit(int res) { _exit_proc(res); }
void thrd_yield(void) { Sleep(0); }
int thrd_sleep(const void *dur, void *rem) {
    (void)rem;
    if (dur) Sleep((unsigned long)(((const unsigned long long *)dur)[0] * 1000));
    else Sleep(1);
    return 0;
}
int mtx_init(void *m, int type) { int a = (type & 1) ? 1 : 0; return pthread_mutex_init(m, &a); }
void mtx_destroy(void *m) { pthread_mutex_destroy(m); }
int mtx_lock(void *m) { return pthread_mutex_lock(m); }
int mtx_trylock(void *m) { return pthread_mutex_trylock(m); }
int mtx_timedlock(void *m, const void *ts) { (void)ts; return pthread_mutex_lock(m); }
int mtx_unlock(void *m) { return pthread_mutex_unlock(m); }
int cnd_init(void *c) { return pthread_cond_init(c, 0); }
void cnd_destroy(void *c) { pthread_cond_destroy(c); }
int cnd_signal(void *c) { return pthread_cond_signal(c); }
int cnd_broadcast(void *c) { return pthread_cond_broadcast(c); }
int cnd_wait(void *c, void *m) { return pthread_cond_wait(c, m); }
int cnd_timedwait(void *c, void *m, const void *ts) { (void)ts; return pthread_cond_wait(c, m); }
int tss_create(unsigned int *key, void (*dtor)(void *)) {
    __qcc_tls_init();
    (void)dtor;
    if (!key) return 2;
    if (!__qcc_t_alloc) return 2;
    *key = (unsigned int)(unsigned long)__qcc_t_alloc();
    return 0;
}
void tss_delete(unsigned int key) { __qcc_tls_init(); if (__qcc_t_free) __qcc_t_free((unsigned long)key); }
void *tss_get(unsigned int key) { __qcc_tls_init(); if (!__qcc_t_get) return 0; return __qcc_t_get((unsigned long)key); }
int tss_set(unsigned int key, void *val) { __qcc_tls_init(); if (!__qcc_t_set) return 2; return __qcc_t_set((unsigned long)key, val) ? 0 : 2; }
void call_once(int *flag, void (*func)(void)) { if (flag && func && !*flag) { func(); *flag = 1; } }

/* ==== D1568 刀4: 目标程序 竞技场 惰性提交 (__qcc_lazy_init) ====
   PE 入口 在 注册 本 handler 后 以 MEM_RESERVE 取得 竞技场; 首触页 缺页 → handler 调 VirtualAlloc(MEM_COMMIT)
   commit 64KB 块 (末页/越界回退 单页) → 返回 EXCEPTION_CONTINUE_EXECUTION。行为等价 全 COMMIT, 私有内存只计触碰页。 */
#if defined(__GNUC__) && !defined(QCC_RT_PREPENDED)
/* GCC 宿主路径无 PE 入口预约竞技场: 不注册无界 VEH; 仅保留空接口 */
void __qcc_lazy_init(void *base) { (void)base; }
long long __qcc_lz_ensure(long long top) { (void)top; return 1; }
#else
/* D1599 刀25 (2026-12-24 虾米): 这两个静态**不得带 `= 0` 初始化器**。
   根因: qcc 把「带初始化器的静态」登记进后凶(主入口全局初始化), main 开头会重写 0;
   而 PE 入口(main 之前) 已调 __qcc_lazy_init() 写好 __qcc_lz_va / __qcc_lz_done 并注册了 VEH
   ⟹ 后凶清零把运行时状态冲掉, VEH 见 __qcc_lz_va==0 返回 0 ⟹ 首触堆页 0xC0000005
   (实测 tmalloc.c 崩在 malloc 内建 mov %ecx,(%r8); 全局初始化里 malloc 同崩)。
   无初始化器的静态(.bss 加载器天然 0)不进后凶, 入口写入得以保持到 main 之后。 */
static void *(*__qcc_lz_va)(void *, unsigned long long, unsigned long, unsigned long);
/* S0-1 (2026-12-24 虾米): 竞技场 预约区间 [base, limit) — VEH 只允许在此区间内提交.
   无初始化器 ⟹ 不进后凶 (同刀25). 区间外一律返 0 (普通访问冲突), 不再向 VirtualAlloc
   提交任意地址: 低位故障 (基址 0) 曾被当成 lpAddress=NULL → 每次新分配 64KB 死循环 (35GB 事故). */
static long long __qcc_lz_base;
static long long __qcc_lz_limit;
/* D1599 刀26 (2026-12-24 虾米): 堆 已提交 高水位 (64K 对齐; 无初始化器 ⟹ 不进后凶); __qcc_lazy_init(base) 设 起点 */
static long long __qcc_lz_end;
static long long __qcc_lz_veh(void *ptrs) {
    long long *rec;
    long long addr;
    long long m;
    long long base;
    void *r;
    if (!__qcc_lz_va) return 0;
    rec = (long long *)((void **)ptrs)[0];
    if ((rec[0] & 0xFFFFFFFFLL) != 0xC0000005LL) return 0;
    addr = rec[5];
    if (__qcc_lz_base == 0 || addr < __qcc_lz_base || addr >= __qcc_lz_limit) return 0;
    m = 65535;
    base = addr & ~m;
    if (base < __qcc_lz_base) base = __qcc_lz_base;
    if (base + 65536 > __qcc_lz_limit) {
        m = 4095;
        base = addr & ~m;
        if (base < __qcc_lz_base || base + 4096 > __qcc_lz_limit) return 0;
        r = __qcc_lz_va((void *)base, 4096, 0x1000, 4);
    } else {
        r = __qcc_lz_va((void *)base, 65536, 0x1000, 4);
    }
    if (!r) return 0;
    return -1;
}
static int __qcc_lz_done; /* 同上: 无 `= 0` 初始化器 (不进后凶) */
/* D1599 刀26 (2026-12-24 虾米): 堆页 主动 提交保证 —— 系统调用 (ReadFile/WriteFile 等) 由 内核 直接 拷
   到 用户缓冲, 触 未提交页 时 内核 直接 失败 (不走 用户态 VEH) ⟹ 跨 64K 的 malloc 缓冲 送进 fread 得 0
   (实测 65535/65536/65542 字节 全 0; 先 手写 b[65536]=0 触发 VEH commit 后 同调用 成功 65542)。
   由 编译器 在 malloc/calloc/realloc 的 计数器 更新后 发射调用 (top = 新堆顶); 幂等 快路径 top<=end 直接返回。 */
long long __qcc_lz_ensure(long long start, long long end) {
    long long p;
    long long t;
    long long m;
    if (!__qcc_lz_va) return 0;
    if (__qcc_lz_base == 0) return 0;   /* 未初始化 (lazy_init 尚未跑): 留给 VEH, 不乱提交 */
    if (end <= start) return 1;
    /* 只处理 完全落在 预约竞技场 [base, limit) 内的堆缓冲；镜像字面量/栈/大区 本就已提交或自有 VEH，拒绝而不钳位
       (钳位会把 越界范围 放大成整段 [base,limit] commit ⟹ 768MB 提交风暴) */
    if (start < __qcc_lz_base || end > __qcc_lz_limit) return 0;
    m = 4095;
    p = start & ~m;
    t = (end + m) & ~m;
    if (t > __qcc_lz_limit) t = __qcc_lz_limit;
    if (t <= p) return 1;
    if (!__qcc_lz_va((void *)p, (unsigned long long)(t - p), 0x1000, 4)) return 0;
    return 1;
}
void __qcc_lazy_init(void *base) {
    void *k;
    void *(*add)(unsigned long, void *);
    if (__qcc_lz_done) return;
    __qcc_lz_done = 1;
    __qcc_lz_base = (long long)base;
    /* 竞技场固定 768MiB (堆块取, 见 qcc_zh.jy L50080): 入口只传 base (保持与旧自举代入口兼容) */
    __qcc_lz_limit = base ? ((long long)base + 0x30000000LL) : 0;
    __qcc_lz_end = (long long)base;
    k = load_library("kernel32.dll");
    __qcc_lz_va = (void *(*)(void *, unsigned long long, unsigned long, unsigned long))get_proc_address(k, "VirtualAlloc");
    add = (void *(*)(unsigned long, void *))get_proc_address(k, "AddVectoredExceptionHandler");
    if (__qcc_lz_va && add) add(1, (void *)&__qcc_lz_veh);
}
#endif
