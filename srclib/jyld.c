/* jyld.c — 启元 COFF 链接器 v1（与 C 共生）
 * 输入: COFF 对象 (.o/.obj) + COFF 静态库 (.a/.lib, GNU ar)
 * 输出: PE32+ 可执行文件（ImageBase 0x400000，.text+.data 模型，同 qcc write_pe）
 * 重定位: IMAGE_REL_AMD64_REL32/ADDR32/REL32_1..5/ADDR64/ADDR32NB（v1 集）
 * seed=828 | 2026-08-04
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>

#define MAX_OBJS 1024
#define MAX_SECS 512
#define MAX_SYMS 65536
#define MAX_ARCH 1024
#define NSYMLEN 256

/* ---------- 小端读写 ---------- */
static void w2(FILE *f, int v) { fputc(v & 0xFF, f); fputc((v >> 8) & 0xFF, f); }
static void w4(FILE *f, int v) { fputc(v & 0xFF, f); fputc((v >> 8) & 0xFF, f); fputc((v >> 16) & 0xFF, f); fputc((v >> 24) & 0xFF, f); }
static void w8(FILE *f, long long v) { for (int i = 0; i < 8; i++) { fputc((int)(v & 0xFF), f); v >>= 8; } }
static void pad(FILE *f, int n) { for (int i = 0; i < n; i++) fputc(0, f); }
static void w4_at(uint8_t *at, int v) { at[0]=v&0xFF; at[1]=(v>>8)&0xFF; at[2]=(v>>16)&0xFF; at[3]=(v>>24)&0xFF; }
static void w8_at(uint8_t *at, long long v) { for (int i = 0; i < 8; i++) { at[i]=(uint8_t)(v&0xFF); v>>=8; } }
static int r2(const uint8_t *p) { return p[0] | (p[1] << 8); }
static int r4(const uint8_t *p) { return p[0] | (p[1] << 8) | (p[2] << 16) | ((int)p[3] << 24); }

/* ---------- 对象模型 ---------- */
typedef struct {
    char name[16];
    uint8_t *data;
    int size;             /* SizeOfRawData（文件里真实存在的字节数） */
    int vsize;            /* VirtualSize（节在内存里的完整尺寸；qcc -c 用它表达 .data 的零尾） */
    int va;               /* VirtualAddress（对象文件里 qcc 用它表达 `.data` run 的**目标偏移提示**） */
    int out_off;          /* 在输出节内的偏移（布局时记录） */
    int rva;              /* 输出节基址 + out_off（布局时记录） */
    int chars;
    int align;            /* COFF 节对齐要求（位20-23: log2(对齐)+1），fix 2026-08-07 */
} JSec;

typedef struct {
    char name[NSYMLEN];
    int value;
    int sec;              /* 0=未定义, -1=绝对, >=1 节内 */
    int sc;
    long long resolved_va;
} JSym;

typedef struct {
    int va;
    int sym;
    int type;
} JRel;

typedef struct {
    char *filename;
    int nsec;
    JSec secs[MAX_SECS];
    int nsym;
    int raw_nsym;
    JSym *syms;           /* 动态分配，nsym 项（压缩，跳过辅助符号） */
    int *sym_remap;       /* 原始符号表索引 → 压缩索引 */
    int *nrel;            /* 每节重定位数 */
    JRel *rels;           /* 动态分配：所有节的重定位串接，偏移由 nrel 前缀和 */
    int *rel_off;         /* 每节重定位起始索引 */
    int sec_map[MAX_SECS];
} JObj;

static JObj objs[MAX_OBJS];
static int obj_n = 0;

typedef struct { char name[NSYMLEN]; int obj; int sym; int defined; } GSym;
static GSym gsyms[262144];
static int gsym_n = 0;

/* kernel32 IAT 动态槽（qcc write_pe 同源 + Gate-1 sqlite3 扩展 60+ 函数, fix 2026-08-07） */
static const char *k32_names[] = {
    /* ⚠️ 前 8 项 = qcc CRT 桩 的**硬编码槽位** (核名[] 同序): 0=GetStdHandle 1=WriteFile 2=CreateFileA 3=ReadFile
       4=VirtualAlloc 5=SetFilePointer 6=ExitProcess 7=GetCommandLineA —— **不可插入/删除** (gen_crt 用 +8*6 / +8*7)。
       R543 根治 (2026-10-07 虾米): C10f 曾把 "LoadLibraryA" 插在 索引 4 ⟹ 后 8 项 全体 **后移一** ⟹ 桩 的 槽 6 实际 call SetFilePointer、
       槽 7 实际 call **ExitProcess** ⟹ 进程 在 argv 解析 处 **提前退出** (退码 = 垃圾地址, 无任何输出) ——
       实测 `int main(void){return 42;}` 经 `qcc -c` + `jyld` 得 rc=0x2CE000 而非 42。现 移出 前 8 (仍 按 名 解析, 不受位置影响)。 */
    "GetStdHandle", "WriteFile", "CreateFileA", "ReadFile",
    "VirtualAlloc", "SetFilePointer", "ExitProcess", "GetCommandLineA",
    "LoadLibraryA","FreeLibrary","GetProcAddress", /* C10f 回退 (2026-09-17): 编译器内建符号 load_library 的落点 —— 见 resolve_one 别名表 (位置 ≥8, 不影响 CRT 硬编码槽) */
    "CloseHandle","CreateFileMappingW","CreateFileW","CreateMutexW",
    "DeleteFileA","DeleteFileW","FlushFileBuffers","FlushViewOfFile",
    "FormatMessageA","FormatMessageW","GetCurrentProcessId","GetDiskFreeSpaceA",
    "GetDiskFreeSpaceW","GetFileAttributesA","GetFileAttributesExW","GetFileAttributesW",
    "GetFileSize","GetFullPathNameA","GetFullPathNameW","GetLastError",
    "GetModuleFileNameA", /* 2026-10-19: 对象模式自举 .o 需要 (原 undefined symbol) */
    "GetModuleHandleW","GetProcessHeap","GetSystemInfo","GetSystemTime",
    "GetSystemTimeAsFileTime","GetTempPathA","GetTempPathW","GetTickCount",
    "FindFirstFileW","FindNextFileW","FindClose", /* dirent (fix 2026-08-19): compat/win32/dirent.c 真实现 */
    "GetFileInformationByHandle","GetFileType","PeekNamedPipe", /* mingw_fstat/stat (fix 2026-08-20): prelude stub 移除后需真链接 — 原 _get_osfhandle stub -1 → mingw_fstat EBADF → git init fstat config 失败 */
    "HeapAlloc","HeapCompact","HeapCreate","HeapDestroy","HeapFree",
    "HeapReAlloc","HeapSize","HeapValidate","LocalFree","LockFile","LockFileEx",
    "MapViewOfFile","MultiByteToWideChar","OutputDebugStringA","OutputDebugStringW",
    "QueryPerformanceCounter","SetEndOfFile","Sleep","SystemTimeToFileTime",
    "UnlockFile","UnlockFileEx","UnmapViewOfFile","WaitForSingleObject",
    "WaitForSingleObjectEx","WideCharToMultiByte","AreFileApisANSI",
    "InitializeCriticalSection","DeleteCriticalSection","EnterCriticalSection","LeaveCriticalSection",
    "InitializeConditionVariable","SleepConditionVariableCS","WakeConditionVariable","WakeAllConditionVariable",
    /* C10c (2026-09-17): 链接期真缺口批量补齐 — 未解析符号 - 现有白名单 - msvcrt 白名单 的差集,
       逐符号经 kernel32.dll 导出表核实 (pe_exports.py); 与 prelude C7b/C7c 改真原型后暴露的链接需求一致 */
    "CancelIoEx",
    "ConnectNamedPipe",
    "CreateHardLinkW",
    "CreatePipe",
    "CreateProcessW",
    "DisconnectNamedPipe",
    "DuplicateHandle",
    "FillConsoleOutputCharacterA",
    "FreeEnvironmentStringsW",
    "GetConsoleMode",
    "GetConsoleScreenBufferInfo",
    "GetCurrentDirectoryW",
    "GetDriveTypeW",
    "GetEnvironmentStringsW",
    "GetEnvironmentVariableW",
    "GetExitCodeProcess",
    "GetFileAttributesExA",
    "GetFileInformationByHandleEx",
    "GetFinalPathNameByHandleW",
    "GetHandleInformation",
    "GetLongPathNameW",
    "GetNamedPipeInfo",
    "GetOverlappedResult",
    "GetProcAddress",
    "GetShortPathNameW",
    "GetVersion",
    "GetVolumeInformationW",
    "IsDebuggerPresent",
    "LoadLibraryExA",
    "LocalAlloc",
    "MoveFileExW",
    "OpenProcessToken",
    "Process32First",
    "Process32Next",
    "ReadDirectoryChangesW",
    "RegCloseKey",
    "RegOpenKeyExA",
    "RegQueryValueExA",
    "ResetEvent",
    "SetConsoleCtrlHandler",
    "SetConsoleTextAttribute",
    "SetEnvironmentVariableW",
    "SetEvent",
    "SetFileAttributesW",
    "SetFileTime",
    "SetLastError",
    "SetNamedPipeHandleState",
    "SetStdHandle",
    "TerminateProcess",
    "WaitNamedPipeW",
    "WriteConsoleW",
    /* C13 配套 (2026-09-17): Tls 系列 (pthread.c 暴露) — kernel32 导出表核实 */
    "TlsAlloc",
    "TlsFree",
    "TlsGetValue",
    "TlsSetValue",
    "GetCurrentThreadId"   /* C13 配套 (2026-09-17) */,
    "ConvertThreadToFiber",
    "CreateFiber",
    "SwitchToFiber",
    /* C18a (2026-09-17): prelude 常量型 stub 改真原型后暴露的真链接需求 (kernel32 导出表核实) */
    "GetCurrentProcess",
    "OpenProcess",
    "WaitForMultipleObjects",
    "CreateThread",
    "CreateEventW",
    "CreateNamedPipeW",
    "CreateToolhelp32Snapshot"
};
#define K32_MAX 256  /* C10c (2026-09-17): 128 -> 256 — 本次补 51 项后 已用 127, 扩容留余量 */
static int k32_used[K32_MAX]; /* 槽 → 名字索引 */
static int k32_off[K32_MAX];  /* 槽 → hint/names .data 偏移 */
static int k32_n = 0;         /* 使用槽数 */
static int k32_ilt = 0;       /* kernel32 ILT .data 偏移 (desc OriginalFirstThunk) */
static int k32_dll_off = 0;   /* "kernel32.dll" .data 偏移 */
static int kdesc_off = 0;    /* kernel32 导入描述符 .data 偏移 */
static int mdesc_off = 0;    /* msvcrt 导入描述符 .data 偏移 */
static int g_pdata_rva = 0;  /* .pdata 异常表 RVA (Exception Directory) */
static int g_pdata_len = 0;   /* .pdata 总大小 */
static int g_heap_obj = -1;   /* __qcc_heap_counter 内置对象索引 */
static int g_heap_counter_off = -1;
static int g_self_heap = 0;      /* D-OBJ-HEAP: 本链接 含 自身宿主 __qcc_heap_counter (对象自带) */ /* 该对象 .data 节在 OUT_DATA 缓冲区中的偏移 */
static int g_data_raw_end = 0;      /* D-OBJ (2026-10-20): OUT_DATA 中**真实有内容**的上界（尾部零区不落盘） */

/* ---------- 读取文件 ---------- */
static uint8_t *read_all(const char *path, int *len) {
    FILE *f = fopen(path, "rb");
    if (!f) return NULL;
    fseek(f, 0, SEEK_END);
    long n = ftell(f);
    fseek(f, 0, SEEK_SET);
    uint8_t *b = (uint8_t*)malloc(n + 1);
    if (!b) { fclose(f); return NULL; }
    size_t got = fread(b, 1, n, f);
    fclose(f);
    *len = (int)got;
    return b;
}

/* ---------- COFF 对象解析 ---------- */
static void parse_symname(char *out, int outsz, const uint8_t *nm, const uint8_t *strtab) {
    if (r4(nm) == 0) {
        int off = r4(nm + 4);
        const uint8_t *p = strtab ? strtab + off : NULL;
        int i = 0;
        if (p) while (p[i] && i < outsz - 1) { out[i] = (char)p[i]; i++; }
        out[i] = 0;
    } else {
        int i = 0;
        while (nm[i] && i < 8 && i < outsz - 1) { out[i] = (char)nm[i]; i++; }
        out[i] = 0;
    }
}

static int parse_coff(const char *path, const uint8_t *b, int len) {
    if (len < 20) { fprintf(stderr, "jyld: %s: too small\n", path); return -1; }
    if (r2(b) != 0x8664) { fprintf(stderr, "jyld: %s: not x86-64 COFF\n", path); return -1; }
    int nsec = r2(b + 2);
    int symptr = r4(b + 8);
    int nsym = r4(b + 12);
    int optsz = r2(b + 16);
    if (nsec > MAX_SECS || nsym > MAX_SYMS) { fprintf(stderr, "jyld: %s: too many secs/syms\n", path); return -1; }
    int sec_off = 20 + optsz;
    if (sec_off + nsec * 40 > len) { fprintf(stderr, "jyld: %s: bad section table\n", path); return -1; }

    JObj *o = &objs[obj_n];
    o->filename = strdup(path);
    o->nsec = nsec;
    o->nsym = nsym;
    o->syms = (JSym*)calloc(nsym ? nsym : 1, sizeof(JSym));
    o->sym_remap = (int*)calloc(nsym ? nsym : 1, sizeof(int));
    o->nrel = (int*)calloc(nsec ? nsec : 1, sizeof(int));
    o->rel_off = (int*)calloc(nsec ? nsec : 1, sizeof(int));
    if (!o->syms || !o->sym_remap || !o->nrel || !o->rel_off) { /* fix 2026-08-09 审计: malloc/calloc NULL 检查 */
        fprintf(stderr, "jyld: %s: out of memory\n", path); return -1;
    }
    for (int i = 0; i < nsym; i++) o->sym_remap[i] = -1;
    o->raw_nsym = nsym;

    const uint8_t *strtab = NULL;
    int strtab_len = 0;
    if (symptr > 0 && nsym > 0) {
        int st_off = symptr + nsym * 18;
        if (st_off + 4 <= len) {
            int stl = r4(b + st_off);
            if (stl > 4 && st_off + stl <= len) { strtab = b + st_off; strtab_len = stl; }
        }
    }

    for (int i = 0; i < nsec; i++) {
        const uint8_t *sh = b + sec_off + i * 40;
        JSec *s = &o->secs[i];
        /* 节名: 短名 8 字节，或 "/<offset>" 指向字符串表（gcc 长节名） */
        char raw[9]; memcpy(raw, sh, 8); raw[8] = 0;
        if (raw[0] == '/') {
            long off = atol(raw + 1);
            if (strtab && off >= 0 && off < strtab_len) {
                int k = 0;
                while (strtab[off + k] && k < 15 && off + k < strtab_len) { s->name[k] = (char)strtab[off + k]; k++; }
                s->name[k] = 0;
            } else { s->name[0] = 0; }
        } else {
            memcpy(s->name, raw, 9);
            s->name[8] = 0;
        }
        s->size = r4(sh + 16);
        s->vsize = r4(sh + 8); /* 2026-10-20 (D-OBJ): .data 的 VirtualSize —— qcc -c 只落盘有内容 run */
        if (s->vsize < s->size) s->vsize = s->size;
        s->va = r4(sh + 12);   /* 2026-10-20 (D-OBJ): `.data$N` run 的目标偏移提示（0 = 顺序追加） */
        s->chars = r4(sh + 36); /* 节特征（fix 2026-08-07: 原读 +32 是重定位数域，节对齐取不到） */
        { int av = (s->chars >> 20) & 0xF; s->align = av > 0 ? (1 << (av - 1)) : 1; if (s->align > 0x10000) s->align = 0x10000; } /* fix 2026-08-07: COFF 对齐位20-23（.rdata=32, .bss=128, .text=64） */
        int praw = r4(sh + 20);
        s->data = NULL;
        if (s->size > 0 && praw >= 0 && praw + s->size <= len) {
            s->data = (uint8_t*)malloc(s->size);
            memcpy(s->data, b + praw, s->size);
        }
    }

    int compact = 0;
    for (int i = 0; i < nsym; i++) {
        if (symptr + i * 18 + 18 > len) { /* fix 2026-08-09 审计: 符号条目防御性越界检查 */
            fprintf(stderr, "jyld: %s: symbol table out of bounds\n", path); return -1;
        }
        const uint8_t *sy = b + symptr + i * 18;
        JSym *s = &o->syms[compact];
        parse_symname(s->name, NSYMLEN, sy, strtab);
        s->value = r4(sy + 8);
        s->sec = (int)(int16_t)r2(sy + 12);
        s->sc = sy[16];
        int aux = sy[17];
        o->sym_remap[i] = compact;
        if (aux > 0) {
            for (int k = 1; k <= aux && i + k < nsym; k++) o->sym_remap[i + k] = -1;
            i += aux;
        }
        compact++;
    }
    o->nsym = compact;

    /* 先数总重定位数，再一次性分配 */
    int total_rel = 0;
    for (int i = 0; i < nsec; i++) {
        const uint8_t *sh = b + sec_off + i * 40;
        int nrel = r2(sh + 32);
        /* D-OBJ16 (2026-10-20 虾米): COFF 节头 NumberOfRelocations 只有 16 位。
           qcc 对 >= 0xFFFF 条的节 写逃逸码 0xFFFF, 真实条数放在
           **该节首条重定位的 VirtualAddress** (合成哨兵条, 不参与重定位)。 */
        if (nrel == 0xFFFF) {
            int prel0 = r4(sh + 24);
            if (prel0 < 0 || prel0 + 10 > len) {
                fprintf(stderr, "jyld: %s: reloc count escape out of range\n", path);
                return -1;
            }
            nrel = r4(b + prel0);
            if (nrel < 0) {
                fprintf(stderr, "jyld: %s: bad escaped reloc count\n", path);
                return -1;
            }
        }
        o->nrel[i] = nrel;
        o->rel_off[i] = total_rel;
        total_rel += nrel;
    }
    if (total_rel > 0) {
        o->rels = (JRel*)calloc(total_rel, sizeof(JRel));
        for (int i = 0; i < nsec; i++) {
            const uint8_t *sh = b + sec_off + i * 40;
            int prel = r4(sh + 24);
            int nrel = o->nrel[i];
            int skip = (r2(sh + 32) == 0xFFFF) ? 10 : 0; /* D-OBJ16: 跳过 计数哨兵条 */
            if (nrel > 0) {
                if (prel < 0 || prel + skip + nrel * 10 > len) {
                    fprintf(stderr, "jyld: %s: reloc table out of range\n", path);
                    return -1;
                }
                for (int j = 0; j < nrel; j++) {
                    const uint8_t *rp = b + prel + skip + j * 10;
                    o->rels[o->rel_off[i] + j].va = r4(rp);
                    o->rels[o->rel_off[i] + j].sym = r4(rp + 4);
                    o->rels[o->rel_off[i] + j].type = r2(rp + 8);
                }
            }
        }
    } else {
        o->rels = NULL;
    }
    if (obj_n >= MAX_OBJS) { fprintf(stderr, "jyld: too many object files (%d)\n", obj_n); return -1; } /* fix 2026-08-09 审计: 越界写防御 */
    obj_n++;
    return 0;
}

/* ---------- COFF 静态库（GNU ar） ---------- */
typedef struct { char name[NSYMLEN]; long hdr_off; int size; } ArchMem;
static ArchMem arch_mems[MAX_ARCH];
static int arch_n = 0;
static uint8_t *arch_buf = NULL;
static int arch_len = 0;
static char **arch_sym_names = NULL;
static int *arch_sym_mem = NULL;
static int arch_sym_n = 0;

static int parse_archive(const char *path, const uint8_t *b, int len) {
    if (len < 8 || memcmp(b, "!<arch>\n", 8)) { fprintf(stderr, "jyld: %s: not an archive\n", path); return -1; }
    arch_buf = (uint8_t*)b;
    arch_len = len;

    /* 第一遍：记录所有成员头偏移（符号表成员通常在最前，必须先收集成员） */
    long off = 8;
    while (off + 60 <= len) {
        const uint8_t *h = b + off;
        char nm[17]; memcpy(nm, h, 16); nm[16] = 0;
        char size_s[11]; memcpy(size_s, h + 48, 10); size_s[10] = 0;
        long sz = atol(size_s);
        long data_off = off + 60;
        /* 修整名字（16 字节字段，尾部空格填充） */
        int nlen = 16; while (nlen > 0 && nm[nlen-1] == ' ') nlen--;
        nm[nlen] = 0;
        if (!(nm[0] == '/' && (nlen <= 1 || (nlen == 2 && nm[1] == '/')))) {
            char cname[NSYMLEN]; cname[0] = 0;
            int cn = 0;
            for (int i = 0; i < nlen && nm[i]; i++) {
                if (nm[i] == '/') continue;
                if (cn < NSYMLEN - 1) cname[cn++] = nm[i];
            }
            cname[cn] = 0;
            if (arch_n < MAX_ARCH) {
                arch_mems[arch_n].hdr_off = off;
                arch_mems[arch_n].size = (int)sz;
                memcpy(arch_mems[arch_n].name, cname, NSYMLEN - 1);
                arch_mems[arch_n].name[NSYMLEN - 1] = 0;
                arch_n++;
            }
        }
        off = data_off + sz + (sz & 1);
    }

    /* 第二遍：解析符号表成员（此时成员索引已就绪） */
    off = 8;
    while (off + 60 <= len) {
        const uint8_t *h = b + off;
        char nm[17]; memcpy(nm, h, 16); nm[16] = 0;
        char size_s[11]; memcpy(size_s, h + 48, 10); size_s[10] = 0;
        long sz = atol(size_s);
        long data_off = off + 60;
        int nlen = 16; while (nlen > 0 && nm[nlen-1] == ' ') nlen--;
        nm[nlen] = 0;
        if (nm[0] == '/' && nlen <= 1) {
            if (data_off + 4 <= len) {
                /* GNU ar 的 COFF archive 符号表：count 与成员偏移均为大端 */
                int cnt = ((int)b[data_off] << 24) | (b[data_off+1] << 16) | (b[data_off+2] << 8) | b[data_off+3];
                if (cnt > 0 && cnt < 1000000) {
                    const uint8_t *offs = b + data_off + 4;
                    const uint8_t *names = offs + cnt * 4;
                    arch_sym_names = (char**)malloc(sizeof(char*) * cnt);
                    arch_sym_mem = (int*)malloc(sizeof(int) * cnt);
                    arch_sym_n = cnt;
                    long p = names - b;
                    for (int k = 0; k < cnt; k++) {
                        int memidx = -1;
                        long membase = ((long)offs[k*4] << 24) | (offs[k*4+1] << 16) | (offs[k*4+2] << 8) | offs[k*4+3];
                        for (int m = 0; m < arch_n; m++) if (arch_mems[m].hdr_off == membase) { memidx = m; break; }
                        arch_sym_mem[k] = memidx;
                        const char *np = (const char*)(b + p);
                        arch_sym_names[k] = strdup(np);
                        p += strlen(np) + 1;
                    }
                }
            }
        }
        off = data_off + sz + (sz & 1);
    }
    return 0;
}

static int arch_find_member(const char *sym) {
    for (int i = 0; i < arch_sym_n; i++) {
        if (arch_sym_names[i] && !strcmp(arch_sym_names[i], sym)) return arch_sym_mem[i];
    }
    return -1;
}

/* ---------- 内置辅助对象：__main 空函数（mingw CRT 要求 main 开头调用） ---------- */
static void add_builtin_main(void) {
    JObj *o = &objs[obj_n];
    o->filename = "<builtin>";
    o->nsec = 1;
    o->secs[0].data = (uint8_t*)malloc(1);
    o->secs[0].data[0] = 0xC3; /* ret */
    o->secs[0].size = 1;
    o->secs[0].align = 16; /* 内置 stub：16 对齐即可 */
    memcpy(o->secs[0].name, ".text", 5);
    o->nsym = 1;
    o->syms = (JSym*)calloc(1, sizeof(JSym));
    strcpy(o->syms[0].name, "__main");
    o->syms[0].value = 0;
    o->syms[0].sec = 1;
    o->syms[0].sc = 2;
    o->nrel = (int*)calloc(1, sizeof(int));
    o->rel_off = (int*)calloc(1, sizeof(int));
    o->nrel[0] = 0;
    o->rels = NULL;
    if (obj_n >= MAX_OBJS) { fprintf(stderr, "jyld: too many object files (%d)\n", obj_n); exit(1); } /* fix 2026-08-09 审计: 越界写防御 */
    obj_n++;
}

/* ---------- 内置 errno: 多 .o 链接时提供唯一定义 (compat_prelude.h extern int errno) ---------- */
static void add_builtin_errno(void) {
    JObj *o = &objs[obj_n];
    o->filename = "<builtin-errno>";
    o->nsec = 1;
    o->secs[0].data = (uint8_t*)calloc(4, 1); /* int errno = 0 */
    o->secs[0].size = 4;
    o->secs[0].align = 4;
    memcpy(o->secs[0].name, ".data", 5);
    o->nsym = 1;
    o->syms = (JSym*)calloc(1, sizeof(JSym));
    strcpy(o->syms[0].name, "errno");
    o->syms[0].value = 0;
    o->syms[0].sec = 1;
    o->syms[0].sc = 2; /* 定义 */
    o->nrel = (int*)calloc(1, sizeof(int));
    o->rel_off = (int*)calloc(1, sizeof(int));
    o->nrel[0] = 0;
    o->rels = NULL;
    if (obj_n >= MAX_OBJS) { fprintf(stderr, "jyld: too many object files (%d)\n", obj_n); exit(1); }
    obj_n++;
}

/* ---------- 内置 compiler_flags: compat_prelude.h extern const char *compiler_flags，多 .o 链接时提供唯一定义 ---------- */
static void add_builtin_compiler_flags(void) {
    JObj *o = &objs[obj_n];
    o->filename = "<builtin-compiler-flags>";
    o->nsec = 1;
    o->secs[0].data = (uint8_t*)calloc(8, 1); /* const char *compiler_flags = 0; */
    o->secs[0].size = 8;
    o->secs[0].align = 8;
    memcpy(o->secs[0].name, ".data", 5);
    o->nsym = 1;
    o->syms = (JSym*)calloc(1, sizeof(JSym));
    strcpy(o->syms[0].name, "compiler_flags");
    o->syms[0].value = 0;
    o->syms[0].sec = 1;
    o->syms[0].sc = 2; /* 定义 */
    o->nrel = (int*)calloc(1, sizeof(int));
    o->rel_off = (int*)calloc(1, sizeof(int));
    o->nrel[0] = 0;
    o->rels = NULL;
    if (obj_n >= MAX_OBJS) { fprintf(stderr, "jyld: too many object files (%d)\n", obj_n); exit(1); }
    obj_n++;
}

/* ---------- 内置 __qcc_exc_depth: 异常 试 块深度计数器，多 .o 链接时提供唯一定义 ---------- */
static void add_builtin_exc_depth(void) {
    JObj *o = &objs[obj_n];
    o->filename = "<builtin-exc-depth>";
    o->nsec = 1;
    o->secs[0].data = (uint8_t*)calloc(4, 1); /* int __qcc_exc_depth = 0; */
    o->secs[0].size = 4;
    o->secs[0].align = 4;
    memcpy(o->secs[0].name, ".data", 5);
    o->nsym = 1;
    o->syms = (JSym*)calloc(1, sizeof(JSym));
    strcpy(o->syms[0].name, "__qcc_exc_depth");
    o->syms[0].value = 0;
    o->syms[0].sec = 1;
    o->syms[0].sc = 2;
    o->nrel = (int*)calloc(1, sizeof(int));
    o->rel_off = (int*)calloc(1, sizeof(int));
    o->nrel[0] = 0;
    o->rels = NULL;
    if (obj_n >= MAX_OBJS) { fprintf(stderr, "jyld: too many object files (%d)\n", obj_n); exit(1); }
    obj_n++;
}

/* ---------- 内置 __qcc_heap_counter: qcc -c 内建 malloc/calloc 的共享堆计数器 ---------- */
static void add_builtin_heap_counter(void) {
    JObj *o = &objs[obj_n];
    o->filename = "<builtin-heap>";
    o->nsec = 1;
    o->secs[0].data = (uint8_t*)calloc(8, 1); /* 64 位计数器，初始 0 */
    o->secs[0].size = 8;
    o->secs[0].align = 8;
    memcpy(o->secs[0].name, ".data", 5);
    o->nsym = 1;
    o->syms = (JSym*)calloc(1, sizeof(JSym));
    strcpy(o->syms[0].name, "__qcc_heap_counter");
    o->syms[0].value = 0;
    o->syms[0].sec = 1;
    o->syms[0].sc = 2; /* 定义 */
    o->nrel = (int*)calloc(1, sizeof(int));
    o->rel_off = (int*)calloc(1, sizeof(int));
    o->nrel[0] = 0;
    o->rels = NULL;
    if (obj_n >= MAX_OBJS) { fprintf(stderr, "jyld: too many object files (%d)\n", obj_n); exit(1); }
    obj_n++;
    g_heap_obj = obj_n - 1;
}

/* ---------- C10g (2026-09-17): __qcc_div_check64 stub ---------- */
static GSym *gsym_add(const char *name); /* fwd */
/* 编译器 (F2 运行时除零检查) **自动注入** 对它的调用, 但只有链接模式才带上 qcc_rt.c 的声明/定义;
   -c 模式的产物 ⟹ jyld 链接时缺定义。stub 语义: "未除零, 通过" (mov eax,1; ret)。
   ⚠️ 真除零检测 (除数为 0 时终止) 未实现 —— 记入台账待办。 */
static void add_builtin_divcheck(void) {
    static const char *dns[] = { "__qcc_div_check64", "__qcc_div_check", "__qcc_div_check32" };
    int nd = (int)(sizeof(dns)/sizeof(dns[0]));
    for (int k = 0; k < nd; k++) {
        const char *dn = dns[k];
        GSym *g = gsym_add(dn);
        if (g->defined) continue;
        if (obj_n >= MAX_OBJS) { fprintf(stderr, "jyld: too many object files (%d)\n", obj_n); exit(1); }
        JObj *o = &objs[obj_n];
        memset(o, 0, sizeof(*o));
        o->filename = "<builtin-divcheck>";
        o->nsec = 1;
        o->secs[0].data = (uint8_t*)calloc(6, 1);
        o->secs[0].data[0] = 0xB8; /* mov eax, 1 */
        o->secs[0].data[1] = 1;
        o->secs[0].data[5] = 0xC3; /* ret */
        o->secs[0].size = 6;
        o->secs[0].align = 16;
        memcpy(o->secs[0].name, ".text", 5);
        o->nsym = 1;
        o->syms = (JSym*)calloc(1, sizeof(JSym));
        strcpy(o->syms[0].name, dn);
        o->syms[0].value = 0; o->syms[0].sec = 1; o->syms[0].sc = 2;
        o->nrel = (int*)calloc(1, sizeof(int));
        o->rel_off = (int*)calloc(1, sizeof(int));
        o->nrel[0] = 0;
        obj_n++;
        g->obj = obj_n - 1; g->sym = 0; g->defined = 1;
    }
}

/* ---------- C10e (2026-09-17): 编译器内建函数 _bump_top / _bump_set ---------- */
static GSym *gsym_add(const char *name); /* fwd */
/* qcc -c 把 bump 分配器的 _bump_top() 生成为「读共享堆计数器」并登记为未定义外部符号
   (qcc_zh.jy 内建列表) ⟹ 链接 .o 集合时 jyld 需提供实现。
   语义: _bump_top() 返回计数器, _bump_set(v) 设置之 (与 __qcc_heap_counter 同源)。
   机器码: 8B 04 25 <disp32> C3 (mov eax,[disp32]; ret) / 89 0C 25 <disp32> C3 (mov [disp32],ecx; ret)
   重定位: ADDR32 (0x0002) 指向 __qcc_heap_counter。 */
static void add_builtin_bump(void) {
    static const char *bnames[] = { "_bump_top", "_bump_set" };
    int inc[2]; int inc_n = 0;
    for (int i = 0; i < 2; i++) { GSym *g = gsym_add(bnames[i]); if (!g->defined) inc[inc_n++] = i; }
    if (inc_n == 0) return;
    if (obj_n >= MAX_OBJS) { fprintf(stderr, "jyld: too many object files (%d)\n", obj_n); exit(1); }
    JObj *o = &objs[obj_n];
    memset(o, 0, sizeof(*o));
    o->filename = "<builtin-bump>";
    o->nsec = 1;
    o->secs[0].data = (uint8_t*)calloc(inc_n * 9, 1);
    o->secs[0].size = inc_n * 9;
    o->secs[0].align = 16;
    memcpy(o->secs[0].name, ".text", 5);
    for (int j = 0; j < inc_n; j++) {
        uint8_t *p = o->secs[0].data + j * 9;
        int is_top = !strcmp(bnames[inc[j]], "_bump_top");
        p[0] = (uint8_t)(is_top ? 0x8B : 0x89);
        p[1] = 0x04; p[2] = 0x25;
        p[8] = 0xC3;   /* ret */
    }
    o->nsym = inc_n + 1;
    o->syms = (JSym*)calloc(o->nsym, sizeof(JSym));
    for (int j = 0; j < inc_n; j++) {
        strcpy(o->syms[j].name, bnames[inc[j]]);
        o->syms[j].value = j * 9; o->syms[j].sec = 1; o->syms[j].sc = 2;
    }
    strcpy(o->syms[inc_n].name, "__qcc_heap_counter");
    o->syms[inc_n].sec = 0; o->syms[inc_n].sc = 2;
    o->nrel = (int*)calloc(1, sizeof(int));
    o->rel_off = (int*)calloc(1, sizeof(int));
    o->rels = (JRel*)calloc(inc_n, sizeof(JRel));
    o->nrel[0] = inc_n; o->rel_off[0] = 0;
    for (int j = 0; j < inc_n; j++) {
        o->rels[j].va = j * 9 + 3;
        o->rels[j].sym = inc_n;    /* __qcc_heap_counter */
        o->rels[j].type = 0x0002;  /* IMAGE_REL_AMD64_ADDR32 */
    }
    obj_n++;
    for (int j = 0; j < inc_n; j++) {
        GSym *g = gsym_add(bnames[inc[j]]);
        g->obj = obj_n - 1; g->sym = j; g->defined = 1;
    }
}

/* ---------- 内置 regex stub：compat/regex/regex.c 在 qcc -c 下超时，提供 0 返回值 stub 满足链接 ---------- */
static GSym *gsym_add(const char *name); /* fwd (fix 2026-08-15: ipc stub 在 gsym_add 定义前使用) */
static void add_builtin_regex_stubs(void) {
    static const char *names[] = { "git_regexec", "git_regcomp", "git_regfree", "git_regerror" };
    int n = (int)(sizeof(names) / sizeof(names[0]));
    int include[8]; int inc_n = 0;
    for (int i = 0; i < n; i++) {
        GSym *g = gsym_add(names[i]);
        if (!g->defined) include[inc_n++] = i;
    }
    if (inc_n == 0) return;
    if (obj_n >= MAX_OBJS) { fprintf(stderr, "jyld: too many object files (%d)\n", obj_n); exit(1); }
    JObj *o = &objs[obj_n];
    o->filename = "<builtin-regex>";
    o->nsec = 1;
    o->secs[0].data = (uint8_t*)malloc(inc_n * 6);
    o->secs[0].size = inc_n * 6;
    o->secs[0].align = 16;
    memcpy(o->secs[0].name, ".text", 5);
    for (int j = 0; j < inc_n; j++) {
        o->secs[0].data[j * 6 + 0] = 0xB8; /* mov eax, 0 */
        o->secs[0].data[j * 6 + 1] = 0;
        o->secs[0].data[j * 6 + 2] = 0;
        o->secs[0].data[j * 6 + 3] = 0;
        o->secs[0].data[j * 6 + 4] = 0;
        o->secs[0].data[j * 6 + 5] = 0xC3; /* ret */
    }
    o->nsym = inc_n;
    o->syms = (JSym*)calloc(inc_n ? inc_n : 1, sizeof(JSym));
    o->nrel = (int*)calloc(1, sizeof(int));
    o->rel_off = (int*)calloc(1, sizeof(int));
    o->nrel[0] = 0;
    o->rels = NULL;
    obj_n++;
    for (int j = 0; j < inc_n; j++) {
        GSym *g = gsym_add(names[include[j]]);
        strcpy(o->syms[j].name, names[include[j]]);
        o->syms[j].value = j * 6;
        o->syms[j].sec = 1;
        o->syms[j].sc = 2;
        g->obj = obj_n - 1;
        g->sym = j;
        g->defined = 1;
    }
}

/* ---------- 内置 gettext `_` stub: 恒等返回 msgid ---------- */
static void add_builtin_gettext_stub(void) {
    GSym *g = gsym_add("_");
    if (g->defined) return;
    if (obj_n >= MAX_OBJS) { fprintf(stderr, "jyld: too many object files (%d)\n", obj_n); exit(1); }
    JObj *o = &objs[obj_n];
    o->filename = "<builtin-gettext>";
    o->nsec = 1;
    o->secs[0].data = (uint8_t*)malloc(3);
    o->secs[0].data[0] = 0x48; /* mov rax, rcx */
    o->secs[0].data[1] = 0x89;
    o->secs[0].data[2] = 0xC8;
    o->secs[0].size = 3;
    o->secs[0].align = 16;
    memcpy(o->secs[0].name, ".text", 5);
    o->nsym = 1;
    o->syms = (JSym*)calloc(1, sizeof(JSym));
    strcpy(o->syms[0].name, "_");
    o->syms[0].value = 0;
    o->syms[0].sec = 1;
    o->syms[0].sc = 2;
    o->nrel = (int*)calloc(1, sizeof(int));
    o->rel_off = (int*)calloc(1, sizeof(int));
    o->nrel[0] = 0;
    o->rels = NULL;
    obj_n++;
    g->obj = obj_n - 1;
    g->sym = 0;
    g->defined = 1;
}

/* ---------- 内置 simple-ipc stub：_git_all_objects.py 跳过 compat/simple-ipc/ 下的 win32.c (fix 2026-08-15: ipc_server_run_async undefined) ---------- */
static void add_builtin_ipc_stubs(void) {
    static const char *names[] = {
        "ipc_client_try_connect", "ipc_client_close_connection",
        "ipc_client_send_command_to_connection", "ipc_client_send_command",
        "ipc_server_run_async", "ipc_server_stop_async", "ipc_server_await",
        "ipc_server_free", "ipc_server_run",
        "ipc_get_active_state",
        "has_non_ascii", "update_server_info"
    };
    int n = (int)(sizeof(names) / sizeof(names[0]));
    int include[16]; int inc_n = 0;
    for (int i = 0; i < n; i++) {
        GSym *g = gsym_add(names[i]);
        if (!g->defined) include[inc_n++] = i;
    }
    if (inc_n == 0) return;
    if (obj_n >= MAX_OBJS) { fprintf(stderr, "jyld: too many object files (%d)\n", obj_n); exit(1); }
    JObj *o = &objs[obj_n];
    o->filename = "<builtin-ipc>";
    o->nsec = 1;
    o->secs[0].data = (uint8_t*)malloc(inc_n ? inc_n : 1);
    o->secs[0].size = inc_n;
    o->secs[0].align = 16;
    memcpy(o->secs[0].name, ".text", 5);
    for (int j = 0; j < inc_n; j++) o->secs[0].data[j] = 0xC3; /* ret */
    o->nsym = inc_n;
    o->syms = (JSym*)calloc(inc_n ? inc_n : 1, sizeof(JSym));
    o->nrel = (int*)calloc(1, sizeof(int));
    o->rel_off = (int*)calloc(1, sizeof(int));
    o->nrel[0] = 0;
    o->rels = NULL;
    obj_n++;
    for (int j = 0; j < inc_n; j++) {
        GSym *g = gsym_add(names[include[j]]);
        strcpy(o->syms[j].name, names[include[j]]);
        o->syms[j].value = j;
        o->syms[j].sec = 1;
        o->syms[j].sc = 2;
        g->obj = obj_n - 1;
        g->sym = j;
        g->defined = 1;
    }
}

/* ---------- 全局符号表 ---------- */
static GSym *gsym_add(const char *name) {
    for (int i = 0; i < gsym_n; i++) if (!strcmp(gsyms[i].name, name)) return &gsyms[i];
    if (gsym_n >= 262144) { fprintf(stderr, "jyld: symbol overflow\n"); exit(1); }
    GSym *g = &gsyms[gsym_n++];
    strncpy(g->name, name, NSYMLEN - 1); g->name[NSYMLEN - 1] = 0;
    g->obj = -1; g->sym = -1; g->defined = 0;
    return g;
}

static int k32_slot(const char *name) {
    if (k32_n == 0) { /* qcc CRT stub 固定引用前 8 槽 (fix 2026-08-07: 必须始终有效, 否则 call *IAT 指向 0) */
        for (int i = 0; i < 8 && i < (int)(sizeof(k32_names)/sizeof(k32_names[0])); i++) k32_used[i] = i;
        k32_n = 8;
    }
    const char *mn = name;
    if (mn[0]=='_' && mn[1]=='_' && mn[2]=='i' && mn[3]=='m' && mn[4]=='p' && mn[5]=='_') mn += 6;
    for (int i = 0; i < (int)(sizeof(k32_names)/sizeof(k32_names[0])); i++)
        if (!strcmp(k32_names[i], mn)) {
            for (int s = 0; s < k32_n; s++) if (k32_used[s] == i) return s;
            if (k32_n >= K32_MAX) return -1;
            k32_used[k32_n] = i;
            return k32_n++;
        }
    return -1;
}

/* ===== msvcrt.dll 标准 C 库导入（多 DLL 支持） ===== */
static const char *msvcrt_names[] = {
    "printf","fprintf","sprintf","_snprintf","scanf","fscanf","sscanf","puts","gets",
    "putchar","getchar","malloc","calloc","realloc","free","memcpy","memset",
    "memmove","strlen","strcpy","strncpy","strcmp","strncmp","strcat","strncat","strchr", /* 2026-10-19: +strncat (对象模式自举 .o 需要; 原 undefined symbol) */
    "strrchr","strstr","strtol","strtoul","strtod","atoi","atof","atol","exit","abort","atexit",
    "_strtoi64","_strtoui64","_putenv","_iob",
    "fopen","fclose","fread","fwrite","fseek","ftell","rewind","fgetc","fputc","getc","putc",
    "fgets","fputs","vprintf","vfprintf","vsprintf","_vsnprintf","fflush","perror","rand","srand","qsort",
    "_mkdir","_open","_close","_read","_write","_lseek","_dup","_dup2",
    "_getpid","_isatty","_fileno","_get_osfhandle", /* mingw_fstat fd→HANDLE (fix 2026-08-20): 原 prelude stub -1 → GetFileType(INVALID) → EBADF → git init fstat config 失败 */
    "_unlink","_rmdir","_chmod","_access",
    "_fdopen","_pipe","_popen","_pclose",
    "_stat","_fstat",
    "_errno",
    "strerror","_strerror","_strdup",
    "localeconv","setlocale", /* ORD-20261105-SYSV: lua lua_getlocaledecpoint() ?? localeconv()?ELF ??? <locale.h> ? PE ??????? */
    "_umask","_getcwd","_chdir",
    "bsearch","abs","labs","time","_time64","clock","remove","rename","system","getenv",
    "_findfirst","_findnext","_findclose", /* dirent 兼容: prelude_dirent.c (fix 2026-08-19) */
    "memcmp","memchr","strtok","strspn","strcspn","strpbrk","strcoll","strxfrm",
    "_stricmp","_strnicmp",
    "toupper","tolower","isalpha","isdigit","isalnum","isspace","isupper","islower",
    "isxdigit","isprint","ispunct","iscntrl","isgraph",
    "floor","ceil","sqrt","pow","fabs","fmod","sin","cos","tan","asin","acos","atan",
    "atan2","exp","log","log10","ldexp","frexp","modf",
    "feof","ferror","clearerr","ungetc","freopen","setbuf","setvbuf","tmpfile","tmpnam",
    "signal","raise","setjmp","longjmp","div","mktime","localtime","gmtime","difftime","strftime",
    "_mktime64","_localtime64","_gmtime64","_difftime64",
    "_gmtime64_s","_localtime64_s" /* fix 2026-08-22: gmtime_s/localtime_s 映射到 msvcrt 真函数 (原 compat_prelude stub 返回 0 不填充 tm) */,
    /* C7 (2026-09-16): 宽字符族 + _commit — 原 compat_prelude 以 0-stub 顶替,
       致 compat/mingw.c `wpath[wcslen(wpath)-4]` 常量折叠成 `wpath[-4]` (A2001 误报越界);
       prelude 已改真原型 ⟹ 此处补导入槽。名字均以本机 msvcrt.dll 导出表实测为准。 */
    "wcslen",
    "wcscpy",
    "wcscmp",
    "wcscat",
    "wcschr",
    "wcsncpy",
    "wcsncmp",
    "_wcsicmp",
    "_wcsnicmp",
    "swprintf",
    "_wchmod",
    "_wunlink",
    "_wrename",
    "_waccess",
    "_wchdir",
    "_wmktemp",
    "_wrmdir",
    "_wmkdir",
    "_wfopen",
    "_wfreopen",
    "_commit",
    "_lseeki64"   /* C10b (2026-09-17): msvcrt 真符号 (导出表实测); 解开 11 个 .o 的 undefined '_lseeki64' */,
    /* C10e (2026-09-17): msvcrt 真缺口补全 (导出表核实);
       注: prelude 中 extern 写作 _wpgmprt 疑似拼写有误, msvcrt 真名为 _wpgmptr */
    "_wpgmptr",
    "swprintf_s",
    /* C18a (2026-09-17): 同上 (msvcrt 导出表核实) */
    "_open_osfhandle",
    "_setmode",
    "_flushall",
    "_beginthreadex",
    "setlocale"
};
#define MSVCRT_MAX 256  /* C10b (2026-09-17): 192 -> 256 — 补 _lseeki64 后 已用 191; 扩容留余量 (msvcrt_used/msvcrt_direct_slot 均为 jyld 自身 BSS, 不影响输出 PE 布局) */
static int msvcrt_used[MSVCRT_MAX];       /* 槽 → msvcrt_names 索引(-1=未用) */
static int msvcrt_n = 0;                  /* 使用的槽数 */
static int msvcrt_direct_slot[MSVCRT_MAX]; /* 直接 call 的槽（需 thunk） */
static int k32_thunk_slot[K32_MAX]; /* kernel32 槽 → thunk 序号 (fix 2026-08-07: gcc 地址引用需可执行 thunk) */
static int k32_thunk_n = 0;
static int k32_thunk_idx(int slot) {
    for (int i = 0; i < k32_thunk_n; i++) if (k32_thunk_slot[i] == slot) return i;
    if (k32_thunk_n >= K32_MAX) return -1;
    k32_thunk_slot[k32_thunk_n] = slot;
    return k32_thunk_n++;
}
static int msvcrt_direct_n = 0;
static int msvcrt_end = 0x140;            /* 导入区结束（bss/OUT_DATA 起点，对齐16） */
static int msvcrt_iat_off = 0x140;
/* ===== C10d (2026-09-17): 附加多库导入 (ws2_32 / advapi32 / user32) =====
   背景: C18a 把 prelude 常量型 stub 改真原型后真实 API 调用浮出, 链接闸卡在 ws2_32 的 WSAStartup。
   机制与 msvcrt 同源: 每库一份 IMAge_IMPORT_DESCRIPTOR (desc 必须连续, 末尾一个全 0 terminator)
   + 各自 hint/name 表 + dll 名 + IAT/ILT; 直接调用走 thunk (jmp [IAT])。 */
#define EXTRA_MAX 4
typedef struct {
    const char *dll; const char **names; int n_names;
    int used[256]; int n;
    int direct_slot[256]; int direct_n;
    int desc_off, hint_off, dll_off, iat_off, ilt_off;
} ExtraLib;
static const char *ws2_32_names[] = {
    "FreeAddrInfoEx", "FreeAddrInfoExW", "FreeAddrInfoW", "GetAddrInfoExA", "GetAddrInfoExCancel", "GetAddrInfoExOverlappedResult",
    "GetAddrInfoExW", "GetAddrInfoW", "GetHostNameW", "GetNameInfoW", "InetNtopW", "InetPtonW",
    "SetAddrInfoExA", "SetAddrInfoExW", "WEP", "WPUCompleteOverlappedRequest", "WPUGetProviderPathEx", "WSAAccept",
    "WSAAddressToStringA", "WSAAddressToStringW", "WSAAdvertiseProvider", "WSAAsyncGetHostByAddr", "WSAAsyncGetHostByName", "WSAAsyncGetProtoByName",
    "WSAAsyncGetProtoByNumber", "WSAAsyncGetServByName", "WSAAsyncGetServByPort", "WSAAsyncSelect", "WSACancelAsyncRequest", "WSACancelBlockingCall",
    "WSACleanup", "WSACloseEvent", "WSAConnect", "WSAConnectByList", "WSAConnectByNameA", "WSAConnectByNameW",
    "WSACreateEvent", "WSADuplicateSocketA", "WSADuplicateSocketW", "WSAEnumNameSpaceProvidersA", "WSAEnumNameSpaceProvidersExA", "WSAEnumNameSpaceProvidersExW",
    "WSAEnumNameSpaceProvidersW", "WSAEnumNetworkEvents", "WSAEnumProtocolsA", "WSAEnumProtocolsW", "WSAEventSelect", "WSAGetLastError",
    "WSAGetOverlappedResult", "WSAGetQOSByName", "WSAGetServiceClassInfoA", "WSAGetServiceClassInfoW", "WSAGetServiceClassNameByClassIdA", "WSAGetServiceClassNameByClassIdW",
    "WSAHtonl", "WSAHtons", "WSAInstallServiceClassA", "WSAInstallServiceClassW", "WSAIoctl", "WSAIsBlocking",
    "WSAJoinLeaf", "WSALookupServiceBeginA", "WSALookupServiceBeginW", "WSALookupServiceEnd", "WSALookupServiceNextA", "WSALookupServiceNextW",
    "WSANSPIoctl", "WSANtohl", "WSANtohs", "WSAPoll", "WSAProviderCompleteAsyncCall", "WSAProviderConfigChange",
    "WSARecv", "WSARecvDisconnect", "WSARecvFrom", "WSARemoveServiceClass", "WSAResetEvent", "WSASend",
    "WSASendDisconnect", "WSASendMsg", "WSASendTo", "WSASetBlockingHook", "WSASetEvent", "WSASetLastError",
    "WSASetServiceA", "WSASetServiceW", "WSASocketA", "WSASocketW", "WSAStartup", "WSAStringToAddressA",
    "WSAStringToAddressW", "WSAUnadvertiseProvider", "WSAUnhookBlockingHook", "WSAWaitForMultipleEvents", "WSApSetPostRoutine", "WSCDeinstallProvider",
    "WSCDeinstallProvider32", "WSCDeinstallProviderEx", "WSCEnableNSProvider", "WSCEnableNSProvider32", "WSCEnumNameSpaceProviders32", "WSCEnumNameSpaceProvidersEx32",
    "WSCEnumProtocols", "WSCEnumProtocols32", "WSCEnumProtocolsEx", "WSCGetApplicationCategory", "WSCGetApplicationCategoryEx", "WSCGetProviderInfo",
    "WSCGetProviderInfo32", "WSCGetProviderPath", "WSCGetProviderPath32", "WSCInstallNameSpace", "WSCInstallNameSpace32", "WSCInstallNameSpaceEx",
    "WSCInstallNameSpaceEx2", "WSCInstallNameSpaceEx32", "WSCInstallProvider", "WSCInstallProvider64_32", "WSCInstallProviderAndChains64_32", "WSCInstallProviderEx",
    "WSCSetApplicationCategory", "WSCSetApplicationCategoryEx", "WSCSetProviderInfo", "WSCSetProviderInfo32", "WSCUnInstallNameSpace", "WSCUnInstallNameSpace32",
    "WSCUnInstallNameSpaceEx2", "WSCUpdateProvider", "WSCUpdateProvider32", "WSCUpdateProviderEx", "WSCWriteNameSpaceOrder", "WSCWriteNameSpaceOrder32",
    "WSCWriteProviderOrder", "WSCWriteProviderOrder32", "WSCWriteProviderOrderEx", "WahCloseApcHelper", "WahCloseHandleHelper", "WahCloseNotificationHandleHelper",
    "WahCloseSocketHandle", "WahCloseThread", "WahCompleteRequest", "WahCreateHandleContextTable", "WahCreateNotificationHandle", "WahCreateSocketHandle",
    "WahDestroyHandleContextTable", "WahDisableNonIFSHandleSupport", "WahEnableNonIFSHandleSupport", "WahEnumerateHandleContexts", "WahInsertHandleContext", "WahNotifyAllProcesses",
    "WahOpenApcHelper", "WahOpenCurrentThread", "WahOpenHandleHelper", "WahOpenNotificationHandleHelper", "WahQueueUserApc", "WahReferenceContextByHandle",
    "WahRemoveHandleContext", "WahWaitForNotification", "WahWriteLSPEvent", "__WSAFDIsSet", "accept", "bind",
    "closesocket", "connect", "freeaddrinfo", "getaddrinfo", "gethostbyaddr", "gethostbyname",
    "gethostname", "getnameinfo", "getpeername", "getprotobyname", "getprotobynumber", "getservbyname",
    "getservbyport", "getsockname", "getsockopt", "htonl", "htons", "inet_addr",
    "inet_ntoa", "inet_ntop", "inet_pton", "ioctlsocket", "listen", "ntohl",
    "ntohs", "recv", "recvfrom", "select", "send", "sendto",
    "setsockopt", "shutdown", "socket"

};
static const char *advapi32_names[] = {
    "A_SHAFinal", "A_SHAInit", "A_SHAUpdate", "AbortSystemShutdownA", "AbortSystemShutdownW", "AccessCheck",
    "AccessCheckAndAuditAlarmA", "AccessCheckAndAuditAlarmW", "AccessCheckByType", "AccessCheckByTypeAndAuditAlarmA", "AccessCheckByTypeAndAuditAlarmW", "AccessCheckByTypeResultList",
    "AccessCheckByTypeResultListAndAuditAlarmA", "AccessCheckByTypeResultListAndAuditAlarmByHandleA", "AccessCheckByTypeResultListAndAuditAlarmByHandleW", "AccessCheckByTypeResultListAndAuditAlarmW", "AddAccessAllowedAce", "AddAccessAllowedAceEx",
    "AddAccessAllowedObjectAce", "AddAccessDeniedAce", "AddAccessDeniedAceEx", "AddAccessDeniedObjectAce", "AddAce", "AddAuditAccessAce",
    "AddAuditAccessAceEx", "AddAuditAccessObjectAce", "AddConditionalAce", "AddMandatoryAce", "AddUsersToEncryptedFile", "AddUsersToEncryptedFileEx",
    "AdjustTokenGroups", "AdjustTokenPrivileges", "AllocateAndInitializeSid", "AllocateLocallyUniqueId", "AreAllAccessesGranted", "AreAnyAccessesGranted",
    "AuditComputeEffectivePolicyBySid", "AuditComputeEffectivePolicyByToken", "AuditEnumerateCategories", "AuditEnumeratePerUserPolicy", "AuditEnumerateSubCategories", "AuditFree",
    "AuditLookupCategoryGuidFromCategoryId", "AuditLookupCategoryIdFromCategoryGuid", "AuditLookupCategoryNameA", "AuditLookupCategoryNameW", "AuditLookupSubCategoryNameA", "AuditLookupSubCategoryNameW",
    "AuditQueryGlobalSaclA", "AuditQueryGlobalSaclW", "AuditQueryPerUserPolicy", "AuditQuerySecurity", "AuditQuerySystemPolicy", "AuditSetGlobalSaclA",
    "AuditSetGlobalSaclW", "AuditSetPerUserPolicy", "AuditSetSecurity", "AuditSetSystemPolicy", "BackupEventLogA", "BackupEventLogW",
    "BaseRegCloseKey", "BaseRegCreateKey", "BaseRegDeleteKeyEx", "BaseRegDeleteValue", "BaseRegFlushKey", "BaseRegGetVersion",
    "BaseRegLoadKey", "BaseRegOpenKey", "BaseRegRestoreKey", "BaseRegSaveKeyEx", "BaseRegSetKeySecurity", "BaseRegSetValue",
    "BaseRegUnLoadKey", "BuildExplicitAccessWithNameA", "BuildExplicitAccessWithNameW", "BuildImpersonateExplicitAccessWithNameA", "BuildImpersonateExplicitAccessWithNameW", "BuildImpersonateTrusteeA",
    "BuildImpersonateTrusteeW", "BuildSecurityDescriptorA", "BuildSecurityDescriptorW", "BuildTrusteeWithNameA", "BuildTrusteeWithNameW", "BuildTrusteeWithObjectsAndNameA",
    "BuildTrusteeWithObjectsAndNameW", "BuildTrusteeWithObjectsAndSidA", "BuildTrusteeWithObjectsAndSidW", "BuildTrusteeWithSidA", "BuildTrusteeWithSidW", "CancelOverlappedAccess",
    "ChangeServiceConfig2A", "ChangeServiceConfig2W", "ChangeServiceConfigA", "ChangeServiceConfigW", "CheckForHiberboot", "CheckTokenMembership",
    "ClearEventLogA", "ClearEventLogW", "CloseCodeAuthzLevel", "CloseEncryptedFileRaw", "CloseEventLog", "CloseServiceHandle",
    "CloseThreadWaitChainSession", "CloseTrace", "CommandLineFromMsiDescriptor", "ComputeAccessTokenFromCodeAuthzLevel", "ControlService", "ControlServiceExA",
    "ControlServiceExW", "ControlTraceA", "ControlTraceW", "ConvertAccessToSecurityDescriptorA", "ConvertAccessToSecurityDescriptorW", "ConvertSDToStringSDDomainW",
    "ConvertSDToStringSDRootDomainA", "ConvertSDToStringSDRootDomainW", "ConvertSecurityDescriptorToAccessA", "ConvertSecurityDescriptorToAccessNamedA", "ConvertSecurityDescriptorToAccessNamedW", "ConvertSecurityDescriptorToAccessW",
    "ConvertSecurityDescriptorToStringSecurityDescriptorA", "ConvertSecurityDescriptorToStringSecurityDescriptorW", "ConvertSidToStringSidA", "ConvertSidToStringSidW", "ConvertStringSDToSDDomainA", "ConvertStringSDToSDDomainW",
    "ConvertStringSDToSDRootDomainA", "ConvertStringSDToSDRootDomainW", "ConvertStringSecurityDescriptorToSecurityDescriptorA", "ConvertStringSecurityDescriptorToSecurityDescriptorW", "ConvertStringSidToSidA", "ConvertStringSidToSidW",
    "ConvertToAutoInheritPrivateObjectSecurity", "CopySid", "CreateCodeAuthzLevel", "CreatePrivateObjectSecurity", "CreatePrivateObjectSecurityEx", "CreatePrivateObjectSecurityWithMultipleInheritance",
    "CreateProcessAsUserA", "CreateProcessAsUserW", "CreateProcessWithLogonW", "CreateProcessWithTokenW", "CreateRestrictedToken", "CreateServiceA",
    "CreateServiceEx", "CreateServiceW", "CreateTraceInstanceId", "CreateWellKnownSid", "CredBackupCredentials", "CredDeleteA",
    "CredDeleteW", "CredEncryptAndMarshalBinaryBlob", "CredEnumerateA", "CredEnumerateW", "CredFindBestCredentialA", "CredFindBestCredentialW",
    "CredFree", "CredGetSessionTypes", "CredGetTargetInfoA", "CredGetTargetInfoW", "CredIsMarshaledCredentialA", "CredIsMarshaledCredentialW",
    "CredIsProtectedA", "CredIsProtectedW", "CredMarshalCredentialA", "CredMarshalCredentialW", "CredProfileLoaded", "CredProfileLoadedEx",
    "CredProfileUnloaded", "CredProtectA", "CredProtectW", "CredReadA", "CredReadByTokenHandle", "CredReadDomainCredentialsA",
    "CredReadDomainCredentialsW", "CredReadW", "CredRenameA", "CredRenameW", "CredRestoreCredentials", "CredUnmarshalCredentialA",
    "CredUnmarshalCredentialW", "CredUnprotectA", "CredUnprotectW", "CredWriteA", "CredWriteDomainCredentialsA", "CredWriteDomainCredentialsW",
    "CredWriteW", "CredpConvertCredential", "CredpConvertOneCredentialSize", "CredpConvertTargetInfo", "CredpDecodeCredential", "CredpEncodeCredential",
    "CredpEncodeSecret", "CryptAcquireContextA", "CryptAcquireContextW", "CryptContextAddRef", "CryptCreateHash", "CryptDecrypt",
    "CryptDeriveKey", "CryptDestroyHash", "CryptDestroyKey", "CryptDuplicateHash", "CryptDuplicateKey", "CryptEncrypt",
    "CryptEnumProviderTypesA", "CryptEnumProviderTypesW", "CryptEnumProvidersA", "CryptEnumProvidersW", "CryptExportKey", "CryptGenKey",
    "CryptGenRandom", "CryptGetDefaultProviderA", "CryptGetDefaultProviderW", "CryptGetHashParam", "CryptGetKeyParam", "CryptGetProvParam",
    "CryptGetUserKey", "CryptHashData", "CryptHashSessionKey", "CryptImportKey", "CryptReleaseContext", "CryptSetHashParam",
    "CryptSetKeyParam", "CryptSetProvParam", "CryptSetProviderA", "CryptSetProviderExA", "CryptSetProviderExW", "CryptSetProviderW",
    "CryptSignHashA", "CryptSignHashW", "CryptVerifySignatureA", "CryptVerifySignatureW", "CveEventWrite", "DecryptFileA",
    "DecryptFileW", "DeleteAce", "DeleteService", "DeregisterEventSource", "DestroyPrivateObjectSecurity", "DuplicateEncryptionInfoFile",
    "DuplicateToken", "DuplicateTokenEx", "ElfBackupEventLogFileA", "ElfBackupEventLogFileW", "ElfChangeNotify", "ElfClearEventLogFileA",
    "ElfClearEventLogFileW", "ElfCloseEventLog", "ElfDeregisterEventSource", "ElfFlushEventLog", "ElfNumberOfRecords", "ElfOldestRecord",
    "ElfOpenBackupEventLogA", "ElfOpenBackupEventLogW", "ElfOpenEventLogA", "ElfOpenEventLogW", "ElfReadEventLogA", "ElfReadEventLogW",
    "ElfRegisterEventSourceA", "ElfRegisterEventSourceW", "ElfReportEventA", "ElfReportEventAndSourceW", "ElfReportEventW", "EnableTrace",
    "EnableTraceEx", "EnableTraceEx2", "EncryptFileA", "EncryptFileW", "EncryptedFileKeyInfo", "EncryptionDisable",
    "EnumDependentServicesA", "EnumDependentServicesW", "EnumDynamicTimeZoneInformation", "EnumServiceGroupW", "EnumServicesStatusA", "EnumServicesStatusExA",
    "EnumServicesStatusExW", "EnumServicesStatusW", "EnumerateTraceGuids", "EnumerateTraceGuidsEx", "EqualDomainSid", "EqualPrefixSid",
    "EqualSid", "EventAccessControl", "EventAccessQuery", "EventAccessRemove", "EventActivityIdControl", "EventEnabled",
    "EventProviderEnabled", "EventRegister", "EventSetInformation", "EventUnregister", "EventWrite", "EventWriteEndScenario",
    "EventWriteEx", "EventWriteStartScenario", "EventWriteString", "EventWriteTransfer", "FileEncryptionStatusA", "FileEncryptionStatusW",
    "FindFirstFreeAce", "FlushEfsCache", "FlushTraceA", "FlushTraceW", "FreeEncryptedFileKeyInfo", "FreeEncryptedFileMetadata",
    "FreeEncryptionCertificateHashList", "FreeInheritedFromArray", "FreeSid", "GetAccessPermissionsForObjectA", "GetAccessPermissionsForObjectW", "GetAce",
    "GetAclInformation", "GetAuditedPermissionsFromAclA", "GetAuditedPermissionsFromAclW", "GetCurrentHwProfileA", "GetCurrentHwProfileW", "GetDynamicTimeZoneInformationEffectiveYears",
    "GetEffectiveRightsFromAclA", "GetEffectiveRightsFromAclW", "GetEncryptedFileMetadata", "GetEventLogInformation", "GetExplicitEntriesFromAclA", "GetExplicitEntriesFromAclW",
    "GetFileSecurityA", "GetFileSecurityW", "GetInformationCodeAuthzLevelW", "GetInformationCodeAuthzPolicyW", "GetInheritanceSourceA", "GetInheritanceSourceW",
    "GetKernelObjectSecurity", "GetLengthSid", "GetLocalManagedApplicationData", "GetLocalManagedApplications", "GetManagedApplicationCategories", "GetManagedApplications",
    "GetMultipleTrusteeA", "GetMultipleTrusteeOperationA", "GetMultipleTrusteeOperationW", "GetMultipleTrusteeW", "GetNamedSecurityInfoA", "GetNamedSecurityInfoExA",
    "GetNamedSecurityInfoExW", "GetNamedSecurityInfoW", "GetNumberOfEventLogRecords", "GetOldestEventLogRecord", "GetOverlappedAccessResults", "GetPrivateObjectSecurity",
    "GetSecurityDescriptorControl", "GetSecurityDescriptorDacl", "GetSecurityDescriptorGroup", "GetSecurityDescriptorLength", "GetSecurityDescriptorOwner", "GetSecurityDescriptorRMControl",
    "GetSecurityDescriptorSacl", "GetSecurityInfo", "GetSecurityInfoExA", "GetSecurityInfoExW", "GetServiceDisplayNameA", "GetServiceDisplayNameW",
    "GetServiceKeyNameA", "GetServiceKeyNameW", "GetSidIdentifierAuthority", "GetSidLengthRequired", "GetSidSubAuthority", "GetSidSubAuthorityCount",
    "GetStringConditionFromBinary", "GetThreadWaitChain", "GetTokenInformation", "GetTraceEnableFlags", "GetTraceEnableLevel", "GetTraceLoggerHandle",
    "GetTrusteeFormA", "GetTrusteeFormW", "GetTrusteeNameA", "GetTrusteeNameW", "GetTrusteeTypeA", "GetTrusteeTypeW",
    "GetUserNameA", "GetUserNameW", "GetWindowsAccountDomainSid", "I_QueryTagInformation", "I_ScGetCurrentGroupStateW", "I_ScIsSecurityProcess",
    "I_ScPnPGetServiceName", "I_ScQueryServiceConfig", "I_ScRegisterPreshutdownRestart", "I_ScReparseServiceDatabase", "I_ScSendPnPMessage", "I_ScSendTSMessage",
    "I_ScSetServiceBitsA", "I_ScSetServiceBitsW", "I_ScValidatePnPService", "IdentifyCodeAuthzLevelW", "ImpersonateAnonymousToken", "ImpersonateLoggedOnUser",
    "ImpersonateNamedPipeClient", "ImpersonateSelf", "InitializeAcl", "InitializeSecurityDescriptor", "InitializeSid", "InitiateShutdownA",
    "InitiateShutdownW", "InitiateSystemShutdownA", "InitiateSystemShutdownExA", "InitiateSystemShutdownExW", "InitiateSystemShutdownW", "InstallApplication",
    "IsTextUnicode", "IsTokenRestricted", "IsTokenUntrusted", "IsValidAcl", "IsValidRelativeSecurityDescriptor", "IsValidSecurityDescriptor",
    "IsValidSid", "IsWellKnownSid", "LockServiceDatabase", "LogonUserA", "LogonUserExA", "LogonUserExExW",
    "LogonUserExW", "LogonUserW", "LookupAccountNameA", "LookupAccountNameW", "LookupAccountSidA", "LookupAccountSidW",
    "LookupPrivilegeDisplayNameA", "LookupPrivilegeDisplayNameW", "LookupPrivilegeNameA", "LookupPrivilegeNameW", "LookupPrivilegeValueA", "LookupPrivilegeValueW",
    "LookupSecurityDescriptorPartsA", "LookupSecurityDescriptorPartsW", "LsaAddAccountRights", "LsaAddPrivilegesToAccount", "LsaClearAuditLog", "LsaClose",
    "LsaCreateAccount", "LsaCreateSecret", "LsaCreateTrustedDomain", "LsaCreateTrustedDomainEx", "LsaDelete", "LsaDeleteTrustedDomain",
    "LsaEnumerateAccountRights", "LsaEnumerateAccounts", "LsaEnumerateAccountsWithUserRight", "LsaEnumeratePrivileges", "LsaEnumeratePrivilegesOfAccount", "LsaEnumerateTrustedDomains",
    "LsaEnumerateTrustedDomainsEx", "LsaFreeMemory", "LsaGetAppliedCAPIDs", "LsaGetQuotasForAccount", "LsaGetRemoteUserName", "LsaGetSystemAccessAccount",
    "LsaGetUserName", "LsaICLookupNames", "LsaICLookupNamesWithCreds", "LsaICLookupSids", "LsaICLookupSidsWithCreds", "LsaInvokeTrustScanner",
    "LsaLookupNames", "LsaLookupNames2", "LsaLookupPrivilegeDisplayName", "LsaLookupPrivilegeName", "LsaLookupPrivilegeValue", "LsaLookupSids",
    "LsaLookupSids2", "LsaManageSidNameMapping", "LsaNtStatusToWinError", "LsaOpenAccount", "LsaOpenPolicy", "LsaOpenPolicySce",
    "LsaOpenSecret", "LsaOpenTrustedDomain", "LsaOpenTrustedDomainByName", "LsaQueryCAPs", "LsaQueryDomainInformationPolicy", "LsaQueryForestTrustInformation",
    "LsaQueryForestTrustInformation2", "LsaQueryInfoTrustedDomain", "LsaQueryInformationPolicy", "LsaQuerySecret", "LsaQuerySecurityObject", "LsaQueryTrustedDomainInfo",
    "LsaQueryTrustedDomainInfoByName", "LsaRemoveAccountRights", "LsaRemovePrivilegesFromAccount", "LsaRetrievePrivateData", "LsaSetCAPs", "LsaSetDomainInformationPolicy",
    "LsaSetForestTrustInformation", "LsaSetForestTrustInformation2", "LsaSetInformationPolicy", "LsaSetInformationTrustedDomain", "LsaSetQuotasForAccount", "LsaSetSecret",
    "LsaSetSecurityObject", "LsaSetSystemAccessAccount", "LsaSetTrustedDomainInfoByName", "LsaSetTrustedDomainInformation", "LsaStorePrivateData", "MD4Final",
    "MD4Init", "MD4Update", "MD5Final", "MD5Init", "MD5Update", "MIDL_user_free_Ext",
    "MSChapSrvChangePassword", "MSChapSrvChangePassword2", "MakeAbsoluteSD", "MakeAbsoluteSD2", "MakeSelfRelativeSD", "MapGenericMask",
    "NotifyBootConfigStatus", "NotifyChangeEventLog", "NotifyServiceStatusChange", "NotifyServiceStatusChangeA", "NotifyServiceStatusChangeW", "NpGetUserName",
    "ObjectCloseAuditAlarmA", "ObjectCloseAuditAlarmW", "ObjectDeleteAuditAlarmA", "ObjectDeleteAuditAlarmW", "ObjectOpenAuditAlarmA", "ObjectOpenAuditAlarmW",
    "ObjectPrivilegeAuditAlarmA", "ObjectPrivilegeAuditAlarmW", "OpenBackupEventLogA", "OpenBackupEventLogW", "OpenEncryptedFileRawA", "OpenEncryptedFileRawW",
    "OpenEventLogA", "OpenEventLogW", "OpenProcessToken", "OpenSCManagerA", "OpenSCManagerW", "OpenServiceA",
    "OpenServiceW", "OpenThreadToken", "OpenThreadWaitChainSession", "OpenTraceA", "OpenTraceW", "OperationEnd",
    "OperationStart", "PerfAddCounters", "PerfCloseQueryHandle", "PerfCreateInstance", "PerfDecrementULongCounterValue", "PerfDecrementULongLongCounterValue",
    "PerfDeleteCounters", "PerfDeleteInstance", "PerfEnumerateCounterSet", "PerfEnumerateCounterSetInstances", "PerfIncrementULongCounterValue", "PerfIncrementULongLongCounterValue",
    "PerfOpenQueryHandle", "PerfQueryCounterData", "PerfQueryCounterInfo", "PerfQueryCounterSetRegistrationInfo", "PerfQueryInstance", "PerfRegCloseKey",
    "PerfRegEnumKey", "PerfRegEnumValue", "PerfRegQueryInfoKey", "PerfRegQueryValue", "PerfRegSetValue", "PerfSetCounterRefValue",
    "PerfSetCounterSetInfo", "PerfSetULongCounterValue", "PerfSetULongLongCounterValue", "PerfStartProvider", "PerfStartProviderEx", "PerfStopProvider",
    "PrivilegeCheck", "PrivilegedServiceAuditAlarmA", "PrivilegedServiceAuditAlarmW", "ProcessIdleTasks", "ProcessIdleTasksW", "ProcessTrace",
    "QueryAllTracesA", "QueryAllTracesW", "QueryLocalUserServiceName", "QueryRecoveryAgentsOnEncryptedFile", "QuerySecurityAccessMask", "QueryServiceConfig2A",
    "QueryServiceConfig2W", "QueryServiceConfigA", "QueryServiceConfigW", "QueryServiceDynamicInformation", "QueryServiceLockStatusA", "QueryServiceLockStatusW",
    "QueryServiceObjectSecurity", "QueryServiceStatus", "QueryServiceStatusEx", "QueryTraceA", "QueryTraceProcessingHandle", "QueryTraceW",
    "QueryUserServiceName", "QueryUserServiceNameForContext", "QueryUsersOnEncryptedFile", "ReadEncryptedFileRaw", "ReadEventLogA", "ReadEventLogW",
    "RegCloseKey", "RegConnectRegistryA", "RegConnectRegistryExA", "RegConnectRegistryExW", "RegConnectRegistryW", "RegCopyTreeA",
    "RegCopyTreeW", "RegCreateKeyA", "RegCreateKeyExA", "RegCreateKeyExW", "RegCreateKeyTransactedA", "RegCreateKeyTransactedW",
    "RegCreateKeyW", "RegDeleteKeyA", "RegDeleteKeyExA", "RegDeleteKeyExW", "RegDeleteKeyTransactedA", "RegDeleteKeyTransactedW",
    "RegDeleteKeyValueA", "RegDeleteKeyValueW", "RegDeleteKeyW", "RegDeleteTreeA", "RegDeleteTreeW", "RegDeleteValueA",
    "RegDeleteValueW", "RegDisablePredefinedCache", "RegDisablePredefinedCacheEx", "RegDisableReflectionKey", "RegEnableReflectionKey", "RegEnumKeyA",
    "RegEnumKeyExA", "RegEnumKeyExW", "RegEnumKeyW", "RegEnumValueA", "RegEnumValueW", "RegFlushKey",
    "RegGetKeySecurity", "RegGetValueA", "RegGetValueW", "RegLoadAppKeyA", "RegLoadAppKeyW", "RegLoadKeyA",
    "RegLoadKeyW", "RegLoadMUIStringA", "RegLoadMUIStringW", "RegNotifyChangeKeyValue", "RegOpenCurrentUser", "RegOpenKeyA",
    "RegOpenKeyExA", "RegOpenKeyExW", "RegOpenKeyTransactedA", "RegOpenKeyTransactedW", "RegOpenKeyW", "RegOpenUserClassesRoot",
    "RegOverridePredefKey", "RegQueryInfoKeyA", "RegQueryInfoKeyW", "RegQueryMultipleValuesA", "RegQueryMultipleValuesW", "RegQueryReflectionKey",
    "RegQueryValueA", "RegQueryValueExA", "RegQueryValueExW", "RegQueryValueW", "RegRenameKey", "RegReplaceKeyA",
    "RegReplaceKeyW", "RegRestoreKeyA", "RegRestoreKeyW", "RegSaveKeyA", "RegSaveKeyExA", "RegSaveKeyExW",
    "RegSaveKeyW", "RegSetKeySecurity", "RegSetKeyValueA", "RegSetKeyValueW", "RegSetValueA", "RegSetValueExA",
    "RegSetValueExW", "RegSetValueW", "RegUnLoadKeyA", "RegUnLoadKeyW", "RegisterEventSourceA", "RegisterEventSourceW",
    "RegisterIdleTask", "RegisterServiceCtrlHandlerA", "RegisterServiceCtrlHandlerExA", "RegisterServiceCtrlHandlerExW", "RegisterServiceCtrlHandlerW", "RegisterTraceGuidsA",
    "RegisterTraceGuidsW", "RegisterWaitChainCOMCallback", "RemoteRegEnumKeyWrapper", "RemoteRegEnumValueWrapper", "RemoteRegQueryInfoKeyWrapper", "RemoteRegQueryMultipleValues2Wrapper",
    "RemoteRegQueryMultipleValuesWrapper", "RemoteRegQueryValueWrapper", "RemoveTraceCallback", "RemoveUsersFromEncryptedFile", "ReportEventA", "ReportEventW",
    "RevertToSelf", "SafeBaseRegGetKeySecurity", "SaferCloseLevel", "SaferComputeTokenFromLevel", "SaferCreateLevel", "SaferGetLevelInformation",
    "SaferGetPolicyInformation", "SaferIdentifyLevel", "SaferRecordEventLogEntry", "SaferSetLevelInformation", "SaferSetPolicyInformation", "SaferiChangeRegistryScope",
    "SaferiCompareTokenLevels", "SaferiIsDllAllowed", "SaferiIsExecutableFileType", "SaferiPopulateDefaultsInRegistry", "SaferiRecordEventLogEntry", "SaferiSearchMatchingHashRules",
    "SetAclInformation", "SetEncryptedFileMetadata", "SetEntriesInAccessListA", "SetEntriesInAccessListW", "SetEntriesInAclA", "SetEntriesInAclW",
    "SetEntriesInAuditListA", "SetEntriesInAuditListW", "SetFileSecurityA", "SetFileSecurityW", "SetInformationCodeAuthzLevelW", "SetInformationCodeAuthzPolicyW",
    "SetKernelObjectSecurity", "SetNamedSecurityInfoA", "SetNamedSecurityInfoExA", "SetNamedSecurityInfoExW", "SetNamedSecurityInfoW", "SetPrivateObjectSecurity",
    "SetPrivateObjectSecurityEx", "SetSecurityAccessMask", "SetSecurityDescriptorControl", "SetSecurityDescriptorDacl", "SetSecurityDescriptorGroup", "SetSecurityDescriptorOwner",
    "SetSecurityDescriptorRMControl", "SetSecurityDescriptorSacl", "SetSecurityInfo", "SetSecurityInfoExA", "SetSecurityInfoExW", "SetServiceBits",
    "SetServiceObjectSecurity", "SetServiceStatus", "SetThreadToken", "SetTokenInformation", "SetTraceCallback", "SetUserFileEncryptionKey",
    "SetUserFileEncryptionKeyEx", "StartServiceA", "StartServiceCtrlDispatcherA", "StartServiceCtrlDispatcherW", "StartServiceW", "StartTraceA",
    "StartTraceW", "StopTraceA", "StopTraceW", "SystemFunction001", "SystemFunction002", "SystemFunction003",
    "SystemFunction004", "SystemFunction005", "SystemFunction006", "SystemFunction007", "SystemFunction008", "SystemFunction009",
    "SystemFunction010", "SystemFunction011", "SystemFunction012", "SystemFunction013", "SystemFunction014", "SystemFunction015",
    "SystemFunction016", "SystemFunction017", "SystemFunction018", "SystemFunction019", "SystemFunction020", "SystemFunction021",
    "SystemFunction022", "SystemFunction023", "SystemFunction024", "SystemFunction025", "SystemFunction026", "SystemFunction027",
    "SystemFunction028", "SystemFunction029", "SystemFunction030", "SystemFunction031", "SystemFunction032", "SystemFunction033",
    "SystemFunction034", "SystemFunction035", "SystemFunction036", "SystemFunction040", "SystemFunction041", "TraceEvent",
    "TraceEventInstance", "TraceMessage", "TraceMessageVa", "TraceQueryInformation", "TraceSetInformation", "TreeResetNamedSecurityInfoA",
    "TreeResetNamedSecurityInfoW", "TreeSetNamedSecurityInfoA", "TreeSetNamedSecurityInfoW", "TrusteeAccessToObjectA", "TrusteeAccessToObjectW", "UninstallApplication",
    "UnlockServiceDatabase", "UnregisterIdleTask", "UnregisterTraceGuids", "UpdateTraceA", "UpdateTraceW", "UsePinForEncryptedFilesA",
    "UsePinForEncryptedFilesW", "WaitServiceState", "WmiCloseBlock", "WmiDevInstToInstanceNameA", "WmiDevInstToInstanceNameW", "WmiEnumerateGuids",
    "WmiExecuteMethodA", "WmiExecuteMethodW", "WmiFileHandleToInstanceNameA", "WmiFileHandleToInstanceNameW", "WmiFreeBuffer", "WmiMofEnumerateResourcesA",
    "WmiMofEnumerateResourcesW", "WmiNotificationRegistrationA", "WmiNotificationRegistrationW", "WmiOpenBlock", "WmiQueryAllDataA", "WmiQueryAllDataMultipleA",
    "WmiQueryAllDataMultipleW", "WmiQueryAllDataW", "WmiQueryGuidInformation", "WmiQuerySingleInstanceA", "WmiQuerySingleInstanceMultipleA", "WmiQuerySingleInstanceMultipleW",
    "WmiQuerySingleInstanceW", "WmiReceiveNotificationsA", "WmiReceiveNotificationsW", "WmiSetSingleInstanceA", "WmiSetSingleInstanceW", "WmiSetSingleItemA",
    "WmiSetSingleItemW", "WriteEncryptedFileRaw"
};
static const char *user32_names[] = {
    "ActivateKeyboardLayout", "AddClipboardFormatListener", "AddVisualIdentifier", "AdjustWindowRect", "AdjustWindowRectEx", "AdjustWindowRectExForDpi",
    "AlignRects", "AllowForegroundActivation", "AllowSetForegroundWindow", "AnimateWindow", "AnyPopup", "AppendMenuA",
    "AppendMenuW", "AreDpiAwarenessContextsEqual", "ArrangeIconicWindows", "AttachThreadInput", "BeginDeferWindowPos", "BeginPaint",
    "BlockInput", "BringWindowToTop", "BroadcastSystemMessage", "BroadcastSystemMessageA", "BroadcastSystemMessageExA", "BroadcastSystemMessageExW",
    "BroadcastSystemMessageW", "BuildReasonArray", "CalcMenuBar", "CalculatePopupWindowPosition", "CallMsgFilter", "CallMsgFilterA",
    "CallMsgFilterW", "CallNextHookEx", "CallWindowProcA", "CallWindowProcW", "CancelShutdown", "CascadeChildWindows",
    "CascadeWindows", "ChangeClipboardChain", "ChangeDisplaySettingsA", "ChangeDisplaySettingsExA", "ChangeDisplaySettingsExW", "ChangeDisplaySettingsW",
    "ChangeMenuA", "ChangeMenuW", "ChangeWindowMessageFilter", "ChangeWindowMessageFilterEx", "CharLowerA", "CharLowerBuffA",
    "CharLowerBuffW", "CharLowerW", "CharNextA", "CharNextExA", "CharNextW", "CharPrevA",
    "CharPrevExA", "CharPrevW", "CharToOemA", "CharToOemBuffA", "CharToOemBuffW", "CharToOemW",
    "CharUpperA", "CharUpperBuffA", "CharUpperBuffW", "CharUpperW", "CheckBannedOneCoreTransformApi", "CheckDBCSEnabledExt",
    "CheckDlgButton", "CheckMenuItem", "CheckMenuRadioItem", "CheckProcessForClipboardAccess", "CheckProcessSession", "CheckRadioButton",
    "CheckWindowThreadDesktop", "ChildWindowFromPoint", "ChildWindowFromPointEx", "CliImmSetHotKey", "ClientThreadSetup", "ClientToScreen",
    "ClipCursor", "CloseClipboard", "CloseDesktop", "CloseGestureInfoHandle", "CloseTouchInputHandle", "CloseWindow",
    "CloseWindowStation", "ConsoleControl", "ControlMagnification", "CopyAcceleratorTableA", "CopyAcceleratorTableW", "CopyIcon",
    "CopyImage", "CopyRect", "CountClipboardFormats", "CreateAcceleratorTableA", "CreateAcceleratorTableW", "CreateCaret",
    "CreateCursor", "CreateDCompositionHwndTarget", "CreateDesktopA", "CreateDesktopExA", "CreateDesktopExW", "CreateDesktopW",
    "CreateDialogIndirectParamA", "CreateDialogIndirectParamAorW", "CreateDialogIndirectParamW", "CreateDialogParamA", "CreateDialogParamW", "CreateIcon",
    "CreateIconFromResource", "CreateIconFromResourceEx", "CreateIconIndirect", "CreateMDIWindowA", "CreateMDIWindowW", "CreateMenu",
    "CreatePopupMenu", "CreateSyntheticPointerDevice", "CreateSystemThreads", "CreateWindowExA", "CreateWindowExW", "CreateWindowInBand",
    "CreateWindowInBandEx", "CreateWindowIndirect", "CreateWindowStationA", "CreateWindowStationW", "CsrBroadcastSystemMessageExW", "CtxInitUser32",
    "DdeAbandonTransaction", "DdeAccessData", "DdeAddData", "DdeClientTransaction", "DdeCmpStringHandles", "DdeConnect",
    "DdeConnectList", "DdeCreateDataHandle", "DdeCreateStringHandleA", "DdeCreateStringHandleW", "DdeDisconnect", "DdeDisconnectList",
    "DdeEnableCallback", "DdeFreeDataHandle", "DdeFreeStringHandle", "DdeGetData", "DdeGetLastError", "DdeGetQualityOfService",
    "DdeImpersonateClient", "DdeInitializeA", "DdeInitializeW", "DdeKeepStringHandle", "DdeNameService", "DdePostAdvise",
    "DdeQueryConvInfo", "DdeQueryNextServer", "DdeQueryStringA", "DdeQueryStringW", "DdeReconnect", "DdeSetQualityOfService",
    "DdeSetUserHandle", "DdeUnaccessData", "DdeUninitialize", "DefDlgProcA", "DefDlgProcW", "DefFrameProcA",
    "DefFrameProcW", "DefMDIChildProcA", "DefMDIChildProcW", "DefRawInputProc", "DefWindowProcA", "DefWindowProcW",
    "DeferWindowPos", "DeferWindowPosAndBand", "DelegateInput", "DeleteMenu", "DeregisterShellHookWindow", "DestroyAcceleratorTable",
    "DestroyCaret", "DestroyCursor", "DestroyDCompositionHwndTarget", "DestroyIcon", "DestroyMenu", "DestroyReasons",
    "DestroySyntheticPointerDevice", "DestroyWindow", "DialogBoxIndirectParamA", "DialogBoxIndirectParamAorW", "DialogBoxIndirectParamW", "DialogBoxParamA",
    "DialogBoxParamW", "DisableProcessWindowsGhosting", "DispatchMessageA", "DispatchMessageW", "DisplayConfigGetDeviceInfo", "DisplayConfigSetDeviceInfo",
    "DisplayExitWindowsWarnings", "DlgDirListA", "DlgDirListComboBoxA", "DlgDirListComboBoxW", "DlgDirListW", "DlgDirSelectComboBoxExA",
    "DlgDirSelectComboBoxExW", "DlgDirSelectExA", "DlgDirSelectExW", "DoSoundConnect", "DoSoundDisconnect", "DragDetect",
    "DragObject", "DrawAnimatedRects", "DrawCaption", "DrawCaptionTempA", "DrawCaptionTempW", "DrawEdge",
    "DrawFocusRect", "DrawFrame", "DrawFrameControl", "DrawIcon", "DrawIconEx", "DrawMenuBar",
    "DrawMenuBarTemp", "DrawStateA", "DrawStateW", "DrawTextA", "DrawTextExA", "DrawTextExW",
    "DrawTextW", "DwmGetDxRgn", "DwmGetDxSharedSurface", "DwmGetRemoteSessionOcclusionEvent", "DwmGetRemoteSessionOcclusionState", "DwmKernelShutdown",
    "DwmKernelStartup", "DwmLockScreenUpdates", "DwmValidateWindow", "EditWndProc", "EmptyClipboard", "EnableMenuItem",
    "EnableMouseInPointer", "EnableNonClientDpiScaling", "EnableOneCoreTransformMode", "EnableScrollBar", "EnableSessionForMMCSS", "EnableWindow",
    "EndDeferWindowPos", "EndDeferWindowPosEx", "EndDialog", "EndMenu", "EndPaint", "EndTask",
    "EnterReaderModeHelper", "EnumChildWindows", "EnumClipboardFormats", "EnumDesktopWindows", "EnumDesktopsA", "EnumDesktopsW",
    "EnumDisplayDevicesA", "EnumDisplayDevicesW", "EnumDisplayMonitors", "EnumDisplaySettingsA", "EnumDisplaySettingsExA", "EnumDisplaySettingsExW",
    "EnumDisplaySettingsW", "EnumPropsA", "EnumPropsExA", "EnumPropsExW", "EnumPropsW", "EnumThreadWindows",
    "EnumWindowStationsA", "EnumWindowStationsW", "EnumWindows", "EqualRect", "EvaluateProximityToPolygon", "EvaluateProximityToRect",
    "ExcludeUpdateRgn", "ExitWindowsEx", "FillRect", "FindWindowA", "FindWindowExA", "FindWindowExW",
    "FindWindowW", "FlashWindow", "FlashWindowEx", "FrameRect", "FreeDDElParam", "FrostCrashedWindow",
    "GetActiveWindow", "GetAltTabInfo", "GetAltTabInfoA", "GetAltTabInfoW", "GetAncestor", "GetAppCompatFlags",
    "GetAppCompatFlags2", "GetAsyncKeyState", "GetAutoRotationState", "GetAwarenessFromDpiAwarenessContext", "GetCIMSSM", "GetCapture",
    "GetCaretBlinkTime", "GetCaretPos", "GetClassInfoA", "GetClassInfoExA", "GetClassInfoExW", "GetClassInfoW",
    "GetClassLongA", "GetClassLongPtrA", "GetClassLongPtrW", "GetClassLongW", "GetClassNameA", "GetClassNameW",
    "GetClassWord", "GetClientRect", "GetClipCursor", "GetClipboardAccessToken", "GetClipboardData", "GetClipboardFormatNameA",
    "GetClipboardFormatNameW", "GetClipboardOwner", "GetClipboardSequenceNumber", "GetClipboardViewer", "GetComboBoxInfo", "GetCurrentInputMessageSource",
    "GetCursor", "GetCursorFrameInfo", "GetCursorInfo", "GetCursorPos", "GetDC", "GetDCEx",
    "GetDesktopID", "GetDesktopWindow", "GetDialogBaseUnits", "GetDialogControlDpiChangeBehavior", "GetDialogDpiChangeBehavior", "GetDisplayAutoRotationPreferences",
    "GetDisplayConfigBufferSizes", "GetDlgCtrlID", "GetDlgItem", "GetDlgItemInt", "GetDlgItemTextA", "GetDlgItemTextW",
    "GetDoubleClickTime", "GetDpiAwarenessContextForProcess", "GetDpiForMonitorInternal", "GetDpiForSystem", "GetDpiForWindow", "GetDpiFromDpiAwarenessContext",
    "GetExtendedPointerDeviceProperty", "GetFocus", "GetForegroundWindow", "GetGUIThreadInfo", "GetGestureConfig", "GetGestureExtraArgs",
    "GetGestureInfo", "GetGuiResources", "GetIconInfo", "GetIconInfoExA", "GetIconInfoExW", "GetInputDesktop",
    "GetInputLocaleInfo", "GetInputState", "GetInternalWindowPos", "GetKBCodePage", "GetKeyNameTextA", "GetKeyNameTextW",
    "GetKeyState", "GetKeyboardLayout", "GetKeyboardLayoutList", "GetKeyboardLayoutNameA", "GetKeyboardLayoutNameW", "GetKeyboardState",
    "GetKeyboardType", "GetLastActivePopup", "GetLastInputInfo", "GetLayeredWindowAttributes", "GetListBoxInfo", "GetMagnificationDesktopColorEffect",
    "GetMagnificationDesktopMagnification", "GetMagnificationDesktopSamplingMode", "GetMagnificationLensCtxInformation", "GetMenu", "GetMenuBarInfo", "GetMenuCheckMarkDimensions",
    "GetMenuContextHelpId", "GetMenuDefaultItem", "GetMenuInfo", "GetMenuItemCount", "GetMenuItemID", "GetMenuItemInfoA",
    "GetMenuItemInfoW", "GetMenuItemRect", "GetMenuState", "GetMenuStringA", "GetMenuStringW", "GetMessageA",
    "GetMessageExtraInfo", "GetMessagePos", "GetMessageTime", "GetMessageW", "GetMonitorInfoA", "GetMonitorInfoW",
    "GetMouseMovePointsEx", "GetNextDlgGroupItem", "GetNextDlgTabItem", "GetOpenClipboardWindow", "GetParent", "GetPhysicalCursorPos",
    "GetPointerCursorId", "GetPointerDevice", "GetPointerDeviceCursors", "GetPointerDeviceInputSpace", "GetPointerDeviceOrientation", "GetPointerDeviceProperties",
    "GetPointerDeviceRects", "GetPointerDevices", "GetPointerFrameArrivalTimes", "GetPointerFrameInfo", "GetPointerFrameInfoHistory", "GetPointerFramePenInfo",
    "GetPointerFramePenInfoHistory", "GetPointerFrameTimes", "GetPointerFrameTouchInfo", "GetPointerFrameTouchInfoHistory", "GetPointerInfo", "GetPointerInfoHistory",
    "GetPointerInputTransform", "GetPointerPenInfo", "GetPointerPenInfoHistory", "GetPointerTouchInfo", "GetPointerTouchInfoHistory", "GetPointerType",
    "GetPriorityClipboardFormat", "GetProcessDefaultLayout", "GetProcessDpiAwarenessInternal", "GetProcessUIContextInformation", "GetProcessWindowStation", "GetProgmanWindow",
    "GetPropA", "GetPropW", "GetQueueStatus", "GetRawInputBuffer", "GetRawInputData", "GetRawInputDeviceInfoA",
    "GetRawInputDeviceInfoW", "GetRawInputDeviceList", "GetRawPointerDeviceData", "GetReasonTitleFromReasonCode", "GetRegisteredRawInputDevices", "GetScrollBarInfo",
    "GetScrollInfo", "GetScrollPos", "GetScrollRange", "GetSendMessageReceiver", "GetShellChangeNotifyWindow", "GetShellWindow",
    "GetSubMenu", "GetSysColor", "GetSysColorBrush", "GetSystemDpiForProcess", "GetSystemMenu", "GetSystemMetrics",
    "GetSystemMetricsForDpi", "GetTabbedTextExtentA", "GetTabbedTextExtentW", "GetTaskmanWindow", "GetThreadDesktop", "GetThreadDpiAwarenessContext",
    "GetThreadDpiHostingBehavior", "GetTitleBarInfo", "GetTopLevelWindow", "GetTopWindow", "GetTouchInputInfo", "GetUnpredictedMessagePos",
    "GetUpdateRect", "GetUpdateRgn", "GetUpdatedClipboardFormats", "GetUserObjectInformationA", "GetUserObjectInformationW", "GetUserObjectSecurity",
    "GetWinStationInfo", "GetWindow", "GetWindowBand", "GetWindowCompositionAttribute", "GetWindowCompositionInfo", "GetWindowContextHelpId",
    "GetWindowDC", "GetWindowDisplayAffinity", "GetWindowDpiAwarenessContext", "GetWindowDpiHostingBehavior", "GetWindowFeedbackSetting", "GetWindowInfo",
    "GetWindowLongA", "GetWindowLongPtrA", "GetWindowLongPtrW", "GetWindowLongW", "GetWindowMinimizeRect", "GetWindowModuleFileName",
    "GetWindowModuleFileNameA", "GetWindowModuleFileNameW", "GetWindowPlacement", "GetWindowProcessHandle", "GetWindowRect", "GetWindowRgn",
    "GetWindowRgnBox", "GetWindowRgnEx", "GetWindowTextA", "GetWindowTextLengthA", "GetWindowTextLengthW", "GetWindowTextW",
    "GetWindowThreadProcessId", "GetWindowWord", "GhostWindowFromHungWindow", "GrayStringA", "GrayStringW", "HandleDelegatedInput",
    "HideCaret", "HiliteMenuItem", "HungWindowFromGhostWindow", "IMPGetIMEA", "IMPGetIMEW", "IMPQueryIMEA",
    "IMPQueryIMEW", "IMPSetIMEA", "IMPSetIMEW", "ImpersonateDdeClientWindow", "InSendMessage", "InSendMessageEx",
    "InflateRect", "InheritWindowMonitor", "InitDManipHook", "InitializeGenericHidInjection", "InitializeInputDeviceInjection", "InitializeLpkHooks",
    "InitializePointerDeviceInjection", "InitializePointerDeviceInjectionEx", "InitializeTouchInjection", "InjectDeviceInput", "InjectGenericHidInput", "InjectKeyboardInput",
    "InjectMouseInput", "InjectPointerInput", "InjectSyntheticPointerInput", "InjectTouchInput", "InputSpaceRegionFromPoint", "InsertMenuA",
    "InsertMenuItemA", "InsertMenuItemW", "InsertMenuW", "InternalGetWindowIcon", "InternalGetWindowText", "IntersectRect",
    "InvalidateRect", "InvalidateRgn", "InvertRect", "IsCharAlphaA", "IsCharAlphaNumericA", "IsCharAlphaNumericW",
    "IsCharAlphaW", "IsCharLowerA", "IsCharLowerW", "IsCharUpperA", "IsCharUpperW", "IsChild",
    "IsClipboardFormatAvailable", "IsDialogMessage", "IsDialogMessageA", "IsDialogMessageW", "IsDlgButtonChecked", "IsGUIThread",
    "IsHungAppWindow", "IsIconic", "IsImmersiveProcess", "IsInDesktopWindowBand", "IsMenu", "IsMouseInPointerEnabled",
    "IsOneCoreTransformMode", "IsProcessDPIAware", "IsQueueAttached", "IsRectEmpty", "IsSETEnabled", "IsServerSideWindow",
    "IsThreadDesktopComposited", "IsThreadMessageQueueAttached", "IsThreadTSFEventAware", "IsTopLevelWindow", "IsTouchWindow", "IsValidDpiAwarenessContext",
    "IsWinEventHookInstalled", "IsWindow", "IsWindowArranged", "IsWindowEnabled", "IsWindowInDestroy", "IsWindowRedirectedForPrint",
    "IsWindowUnicode", "IsWindowVisible", "IsWow64Message", "IsZoomed", "KillTimer", "LoadAcceleratorsA",
    "LoadAcceleratorsW", "LoadBitmapA", "LoadBitmapW", "LoadCursorA", "LoadCursorFromFileA", "LoadCursorFromFileW",
    "LoadCursorW", "LoadIconA", "LoadIconW", "LoadImageA", "LoadImageW", "LoadKeyboardLayoutA",
    "LoadKeyboardLayoutEx", "LoadKeyboardLayoutW", "LoadLocalFonts", "LoadMenuA", "LoadMenuIndirectA", "LoadMenuIndirectW",
    "LoadMenuW", "LoadRemoteFonts", "LoadStringA", "LoadStringW", "LockSetForegroundWindow", "LockWindowStation",
    "LockWindowUpdate", "LockWorkStation", "LogicalToPhysicalPoint", "LogicalToPhysicalPointForPerMonitorDPI", "LookupIconIdFromDirectory", "LookupIconIdFromDirectoryEx",
    "MBToWCSEx", "MBToWCSExt", "MB_GetString", "MITGetCursorUpdateHandle", "MITSetForegroundRoutingInfo", "MITSetInputDelegationMode",
    "MITSetLastInputRecipient", "MITSynthesizeTouchInput", "MakeThreadTSFEventAware", "MapDialogRect", "MapPointsByVisualIdentifier", "MapVirtualKeyA",
    "MapVirtualKeyExA", "MapVirtualKeyExW", "MapVirtualKeyW", "MapVisualRelativePoints", "MapWindowPoints", "MenuItemFromPoint",
    "MenuWindowProcA", "MenuWindowProcW", "MessageBeep", "MessageBoxA", "MessageBoxExA", "MessageBoxExW",
    "MessageBoxIndirectA", "MessageBoxIndirectW", "MessageBoxTimeoutA", "MessageBoxTimeoutW", "MessageBoxW", "ModifyMenuA",
    "ModifyMenuW", "MonitorFromPoint", "MonitorFromRect", "MonitorFromWindow", "MoveWindow", "MsgWaitForMultipleObjects",
    "MsgWaitForMultipleObjectsEx", "NotifyOverlayWindow", "NotifyWinEvent", "OemKeyScan", "OemToCharA", "OemToCharBuffA",
    "OemToCharBuffW", "OemToCharW", "OffsetRect", "OpenClipboard", "OpenDesktopA", "OpenDesktopW",
    "OpenIcon", "OpenInputDesktop", "OpenThreadDesktop", "OpenWindowStationA", "OpenWindowStationW", "PackDDElParam",
    "PackTouchHitTestingProximityEvaluation", "PaintDesktop", "PaintMenuBar", "PaintMonitor", "PeekMessageA", "PeekMessageW",
    "PhysicalToLogicalPoint", "PhysicalToLogicalPointForPerMonitorDPI", "PostMessageA", "PostMessageW", "PostQuitMessage", "PostThreadMessageA",
    "PostThreadMessageW", "PrintWindow", "PrivateExtractIconExA", "PrivateExtractIconExW", "PrivateExtractIconsA", "PrivateExtractIconsW",
    "PrivateRegisterICSProc", "PtInRect", "QueryBSDRWindow", "QueryDisplayConfig", "QuerySendMessage", "RIMAddInputObserver",
    "RIMAreSiblingDevices", "RIMDeviceIoControl", "RIMEnableMonitorMappingForDevice", "RIMFreeInputBuffer", "RIMGetDevicePreparsedData", "RIMGetDevicePreparsedDataLockfree",
    "RIMGetDeviceProperties", "RIMGetDevicePropertiesLockfree", "RIMGetPhysicalDeviceRect", "RIMGetSourceProcessId", "RIMObserveNextInput", "RIMOnPnpNotification",
    "RIMOnTimerNotification", "RIMQueryDevicePath", "RIMReadInput", "RIMRegisterForInput", "RIMRemoveInputObserver", "RIMSetExtendedDeviceProperty",
    "RIMSetTestModeStatus", "RIMUnregisterForInput", "RIMUpdateInputObserverRegistration", "RealChildWindowFromPoint", "RealGetWindowClass", "RealGetWindowClassA",
    "RealGetWindowClassW", "ReasonCodeNeedsBugID", "ReasonCodeNeedsComment", "RecordShutdownReason", "RedrawWindow", "RegisterBSDRWindow",
    "RegisterClassA", "RegisterClassExA", "RegisterClassExW", "RegisterClassW", "RegisterClipboardFormatA", "RegisterClipboardFormatW",
    "RegisterDManipHook", "RegisterDeviceNotificationA", "RegisterDeviceNotificationW", "RegisterErrorReportingDialog", "RegisterFrostWindow", "RegisterGhostWindow",
    "RegisterHotKey", "RegisterLogonProcess", "RegisterMessagePumpHook", "RegisterPointerDeviceNotifications", "RegisterPointerInputTarget", "RegisterPointerInputTargetEx",
    "RegisterPowerSettingNotification", "RegisterRawInputDevices", "RegisterServicesProcess", "RegisterSessionPort", "RegisterShellHookWindow", "RegisterSuspendResumeNotification",
    "RegisterSystemThread", "RegisterTasklist", "RegisterTouchHitTestingWindow", "RegisterTouchWindow", "RegisterUserApiHook", "RegisterWindowMessageA",
    "RegisterWindowMessageW", "ReleaseCapture", "ReleaseDC", "ReleaseDwmHitTestWaiters", "RemoveClipboardFormatListener", "RemoveInjectionDevice",
    "RemoveMenu", "RemovePropA", "RemovePropW", "RemoveThreadTSFEventAwareness", "RemoveVisualIdentifier", "ReplyMessage",
    "ReportInertia", "ResolveDesktopForWOW", "ReuseDDElParam", "ScreenToClient", "ScrollChildren", "ScrollDC",
    "ScrollWindow", "ScrollWindowEx", "SendDlgItemMessageA", "SendDlgItemMessageW", "SendIMEMessageExA", "SendIMEMessageExW",
    "SendInput", "SendMessageA", "SendMessageCallbackA", "SendMessageCallbackW", "SendMessageTimeoutA", "SendMessageTimeoutW",
    "SendMessageW", "SendNotifyMessageA", "SendNotifyMessageW", "SetActiveWindow", "SetCapture", "SetCaretBlinkTime",
    "SetCaretPos", "SetClassLongA", "SetClassLongPtrA", "SetClassLongPtrW", "SetClassLongW", "SetClassWord",
    "SetClipboardData", "SetClipboardViewer", "SetCoalescableTimer", "SetCoreWindow", "SetCursor", "SetCursorContents",
    "SetCursorPos", "SetDebugErrorLevel", "SetDeskWallpaper", "SetDesktopColorTransform", "SetDialogControlDpiChangeBehavior", "SetDialogDpiChangeBehavior",
    "SetDisplayAutoRotationPreferences", "SetDisplayConfig", "SetDlgItemInt", "SetDlgItemTextA", "SetDlgItemTextW", "SetDoubleClickTime",
    "SetFeatureReportResponse", "SetFocus", "SetForegroundWindow", "SetFullscreenMagnifierOffsetsDWMUpdated", "SetGestureConfig", "SetInternalWindowPos",
    "SetKeyboardState", "SetLastErrorEx", "SetLayeredWindowAttributes", "SetMagnificationDesktopColorEffect", "SetMagnificationDesktopMagnification", "SetMagnificationDesktopMagnifierOffsetsDWMUpdated",
    "SetMagnificationDesktopSamplingMode", "SetMagnificationLensCtxInformation", "SetMenu", "SetMenuContextHelpId", "SetMenuDefaultItem", "SetMenuInfo",
    "SetMenuItemBitmaps", "SetMenuItemInfoA", "SetMenuItemInfoW", "SetMessageExtraInfo", "SetMessageQueue", "SetMirrorRendering",
    "SetParent", "SetPhysicalCursorPos", "SetPointerDeviceInputSpace", "SetProcessDPIAware", "SetProcessDefaultLayout", "SetProcessDpiAwarenessContext",
    "SetProcessDpiAwarenessInternal", "SetProcessRestrictionExemption", "SetProcessWindowStation", "SetProgmanWindow", "SetPropA", "SetPropW",
    "SetRect", "SetRectEmpty", "SetScrollInfo", "SetScrollPos", "SetScrollRange", "SetShellChangeNotifyWindow",
    "SetShellWindow", "SetShellWindowEx", "SetSysColors", "SetSysColorsTemp", "SetSystemCursor", "SetSystemMenu",
    "SetTaskmanWindow", "SetThreadDesktop", "SetThreadDpiAwarenessContext", "SetThreadDpiHostingBehavior", "SetThreadInputBlocked", "SetTimer",
    "SetUserObjectInformationA", "SetUserObjectInformationW", "SetUserObjectSecurity", "SetWinEventHook", "SetWindowBand", "SetWindowCompositionAttribute",
    "SetWindowCompositionTransition", "SetWindowContextHelpId", "SetWindowDisplayAffinity", "SetWindowFeedbackSetting", "SetWindowLongA", "SetWindowLongPtrA",
    "SetWindowLongPtrW", "SetWindowLongW", "SetWindowPlacement", "SetWindowPos", "SetWindowRgn", "SetWindowRgnEx",
    "SetWindowStationUser", "SetWindowTextA", "SetWindowTextW", "SetWindowWord", "SetWindowsHookA", "SetWindowsHookExA",
    "SetWindowsHookExAW", "SetWindowsHookExW", "SetWindowsHookW", "ShowCaret", "ShowCursor", "ShowOwnedPopups",
    "ShowScrollBar", "ShowStartGlass", "ShowSystemCursor", "ShowWindow", "ShowWindowAsync", "ShutdownBlockReasonCreate",
    "ShutdownBlockReasonDestroy", "ShutdownBlockReasonQuery", "SignalRedirectionStartComplete", "SkipPointerFrameMessages", "SoftModalMessageBox", "SoundSentry",
    "SubtractRect", "SwapMouseButton", "SwitchDesktop", "SwitchDesktopWithFade", "SwitchToThisWindow", "SystemParametersInfoA",
    "SystemParametersInfoForDpi", "SystemParametersInfoW", "TabbedTextOutA", "TabbedTextOutW", "TileChildWindows", "TileWindows",
    "ToAscii", "ToAsciiEx", "ToUnicode", "ToUnicodeEx", "TrackMouseEvent", "TrackPopupMenu",
    "TrackPopupMenuEx", "TranslateAccelerator", "TranslateAcceleratorA", "TranslateAcceleratorW", "TranslateMDISysAccel", "TranslateMessage",
    "TranslateMessageEx", "UndelegateInput", "UnhookWinEvent", "UnhookWindowsHook", "UnhookWindowsHookEx", "UnionRect",
    "UnloadKeyboardLayout", "UnlockWindowStation", "UnpackDDElParam", "UnregisterClassA", "UnregisterClassW", "UnregisterDeviceNotification",
    "UnregisterHotKey", "UnregisterMessagePumpHook", "UnregisterPointerInputTarget", "UnregisterPointerInputTargetEx", "UnregisterPowerSettingNotification", "UnregisterSessionPort",
    "UnregisterSuspendResumeNotification", "UnregisterTouchWindow", "UnregisterUserApiHook", "UpdateDefaultDesktopThumbnail", "UpdateLayeredWindow", "UpdateLayeredWindowIndirect",
    "UpdatePerUserSystemParameters", "UpdateWindow", "UpdateWindowInputSinkHints", "User32InitializeImmEntryTable", "UserClientDllInitialize", "UserHandleGrantAccess",
    "UserLpkPSMTextOut", "UserLpkTabbedTextOut", "UserRealizePalette", "UserRegisterWowHandlers", "VRipOutput", "VTagOutput",
    "ValidateRect", "ValidateRgn", "VkKeyScanA", "VkKeyScanExA", "VkKeyScanExW", "VkKeyScanW",
    "WCSToMBEx", "WINNLSEnableIME", "WINNLSGetEnableStatus", "WINNLSGetIMEHotkey", "WaitForInputIdle", "WaitForRedirectionStartComplete",
    "WaitMessage", "WinHelpA", "WinHelpW", "WindowFromDC", "WindowFromPhysicalPoint", "WindowFromPoint",
    "_UserTestTokenForInteractive", "gSharedInfo", "gapfnScSendMessage", "keybd_event", "mouse_event", "wsprintfA",
    "wsprintfW", "wvsprintfA", "wvsprintfW"
};
static ExtraLib extras[EXTRA_MAX];
static int extra_n = 0;
static int extra_direct_total = 0;
static int extra_end = 0;
static int extra_find_slot(ExtraLib *e, int mi) {
    for (int s = 0; s < e->n; s++) if (e->used[s] == mi) return s;
    if (e->n >= 256) return -1;
    e->used[e->n] = mi; return e->n++;
}
static int extra_is_direct_slot(ExtraLib *e, int slot) {
    for (int d = 0; d < e->direct_n; d++) if (e->direct_slot[d] == slot) return d;
    return -1;
}
static int g_text_total = 0; /* text 总大小 (layout 计算, write_pe 使用, fix 2026-08-07: 原 write 误含 OUT_DATA → .text 虚拟区与 .data 重叠 → ERROR_BAD_EXE_FORMAT) */         /* msvcrt IAT 起点（.data 内偏移） */

static int msvcrt_find_slot(int mi) {
    for (int s = 0; s < msvcrt_n; s++) if (msvcrt_used[s] == mi) return s;
    if (msvcrt_n >= MSVCRT_MAX) return -1;
    msvcrt_used[msvcrt_n] = mi;
    if (getenv("JYLD_MSVCRT")) fprintf(stderr, "[MSVCRT-SLOT] slot=%d mi=%d\n", msvcrt_n, mi); /* tmp diag t48 */
    return msvcrt_n++;
}
static int msvcrt_is_direct_slot(int slot) {
    for (int d = 0; d < msvcrt_direct_n; d++) if (msvcrt_direct_slot[d] == slot) return d;
    return -1;
}

/* ---------- 符号决议 ---------- */
static void collect_defs(void) {
    for (int oi = 0; oi < obj_n; oi++) {
        JObj *o = &objs[oi];
        for (int si = 0; si < o->nsym; si++) {
            JSym *s = &o->syms[si];
            if (s->sc != 2 || s->sec <= 0) continue;
            GSym *g = gsym_add(s->name);
            if (g->defined) {
                fprintf(stderr, "jyld: duplicate symbol '%s' (%s and %s)\n", s->name,
                        objs[g->obj].filename, o->filename);
                exit(1);
            }
            g->obj = oi; g->sym = si; g->defined = 1;
        }
    }
}

static int resolve_one(GSym *g) {
    if (g->defined) return 0;
    /* C10f 回退 (2026-09-17): `load_library` / `get_proc_address` 是甲言的**编译期内建**
       (qcc_zh.jy 内建名单; 链接模式 下 展开 成 真 LoadLibraryA/GetProcAddress 调用),
       `qcc -c` 下 则 落成 对 这两个 名字 的 未定义 外部符号 ⟹ 与 `_bump_top`/`_bump_set`
       (C10e) **同款**: 由 jyld 提供。此处 用 **名字别名** 指向 kernel32 真导出,
       直接 复用 jyld 既有 的 导入表 + 直接调用 thunk 机制 (无需 自建 机器码)。 */
    const char *rn = g->name;
    if (!strcmp(rn, "load_library")) rn = "LoadLibraryA";
    else if (!strcmp(rn, "get_proc_address")) rn = "GetProcAddress";
    int iat = k32_slot(rn);
    if (iat >= 0) { g->obj = -2; g->sym = iat; g->defined = 1; return 0; }
    /* msvcrt: __imp_X → IAT 槽；X（直接 call）→ thunk */
    {
        const char *mn = g->name;
        int is_imp = 0;
        if (mn[0]=='_' && mn[1]=='_' && mn[2]=='i' && mn[3]=='m' && mn[4]=='p' && mn[5]=='_') {
            is_imp = 1; mn += 6;
        }
        int mi = -1;
        for (int k = 0; k < (int)(sizeof(msvcrt_names)/sizeof(msvcrt_names[0])); k++)
            if (!strcmp(msvcrt_names[k], mn)) { mi = k; break; }
        if (mi < 0) {
            /* alias: C99/POSIX name -> msvcrt export (msvcrt.dll 只导出下划线版) */
            const char *alias = NULL;
            if (!strcmp(mn, "snprintf")) alias = "_snprintf";
            else if (!strcmp(mn, "vsnprintf")) alias = "_vsnprintf";
            else if (!strcmp(mn, "mkdir")) alias = "_mkdir";
            else if (!strcmp(mn, "open")) alias = "_open";
            else if (!strcmp(mn, "close")) alias = "_close";
            else if (!strcmp(mn, "read")) alias = "_read";
            else if (!strcmp(mn, "write")) alias = "_write";
            else if (!strcmp(mn, "lseek")) alias = "_lseek";
            else if (!strcmp(mn, "dup")) alias = "_dup";
            else if (!strcmp(mn, "dup2")) alias = "_dup2";
            else if (!strcmp(mn, "getpid")) alias = "_getpid";
            else if (!strcmp(mn, "isatty")) alias = "_isatty";
            else if (!strcmp(mn, "fileno")) alias = "_fileno";
            else if (!strcmp(mn, "unlink")) alias = "_unlink";
            else if (!strcmp(mn, "rmdir")) alias = "_rmdir";
            else if (!strcmp(mn, "chmod")) alias = "_chmod";
            else if (!strcmp(mn, "access")) alias = "_access";
            else if (!strcmp(mn, "fdopen")) alias = "_fdopen";
            else if (!strcmp(mn, "pipe")) alias = "_pipe";
            else if (!strcmp(mn, "popen")) alias = "_popen";
            else if (!strcmp(mn, "pclose")) alias = "_pclose";
            else if (!strcmp(mn, "strdup")) alias = "_strdup";
            else if (!strcmp(mn, "umask")) alias = "_umask";
            else if (!strcmp(mn, "getcwd")) alias = "_getcwd";
            else if (!strcmp(mn, "chdir")) alias = "_chdir";
            else if (!strcmp(mn, "stat")) alias = "_stat";
            else if (!strcmp(mn, "fstat")) alias = "_fstat";
            else if (!strcmp(mn, "putenv")) alias = "_putenv"; /* fix 2026-08-23 t49e: msvcrt exports only _putenv */
            else if (!strcmp(mn, "lstat")) alias = "_stat";
            if (alias) {
                for (int k = 0; k < (int)(sizeof(msvcrt_names)/sizeof(msvcrt_names[0])); k++)
                    if (!strcmp(msvcrt_names[k], alias)) { mi = k; break; }
            }
        }
        if (mi >= 0) {
            int slot = msvcrt_find_slot(mi);
            if (slot < 0) { fprintf(stderr, "jyld: msvcrt slot overflow\n"); return -1; }
            if (!is_imp && msvcrt_is_direct_slot(slot) < 0)
                msvcrt_direct_slot[msvcrt_direct_n++] = slot;
            g->obj = -3; g->sym = slot; g->defined = 1;
            return 0;
        }
    }
    /* ---- C10d: 附加库 ---- */
    for (int li = 0; li < extra_n; li++) {
        ExtraLib *e = &extras[li];
        const char *xn = g->name;
        int is_imp2 = 0;
        if (xn[0]=='_'&&xn[1]=='_'&&xn[2]=='i'&&xn[3]=='m'&&xn[4]=='p'&&xn[5]=='_') { is_imp2 = 1; xn += 6; }
        int xi = -1;
        for (int k = 0; k < e->n_names; k++) if (!strcmp(e->names[k], xn)) { xi = k; break; }
        if (xi >= 0) {
            int slot = extra_find_slot(e, xi);
            if (slot < 0) { fprintf(stderr, "jyld: %s slot overflow\n", e->dll); return -1; }
            if (!is_imp2 && extra_is_direct_slot(e, slot) < 0) e->direct_slot[e->direct_n++] = slot;
            g->obj = -(4 + li); g->sym = slot; g->defined = 1;
            return 0;
        }
    }
    if (arch_sym_n > 0) {
        int m = arch_find_member(g->name);
        if (getenv("JYLD_DEBUG"))
            fprintf(stderr, "[dbg] lib lookup %s -> member %d (sym_n=%d)\n", g->name, m, arch_sym_n);
        if (m >= 0 && arch_mems[m].size > 0) {
            long off = arch_mems[m].hdr_off + 60;
            int sz = arch_mems[m].size;
            if (off + sz <= arch_len) {
                if (parse_coff(arch_mems[m].name, arch_buf + off, sz) == 0) {
                    JObj *no = &objs[obj_n - 1];
                    for (int si = 0; si < no->nsym; si++) {
                        JSym *s = &no->syms[si];
                        if (s->sc == 2 && s->sec > 0) {
                            GSym *ng = gsym_add(s->name);
                            if (!ng->defined) { ng->obj = obj_n - 1; ng->sym = si; ng->defined = 1; }
                        }
                    }
                    return 1;
                }
            }
        }
    }
    fprintf(stderr, "jyld: undefined symbol '%s'\n", g->name);
    return -1;
}

static void extra_init(void) { /* C10d */
    if (extra_n) return;
    extras[extra_n].dll = "ws2_32.dll";
    extras[extra_n].names = ws2_32_names;
    extras[extra_n].n_names = (int)(sizeof(ws2_32_names)/sizeof(ws2_32_names[0]));
    extra_n++;
    extras[extra_n].dll = "advapi32.dll";           /* C10d-2 */
    extras[extra_n].names = advapi32_names;
    extras[extra_n].n_names = (int)(sizeof(advapi32_names)/sizeof(advapi32_names[0]));
    extra_n++;
    extras[extra_n].dll = "user32.dll";
    extras[extra_n].names = user32_names;
    extras[extra_n].n_names = (int)(sizeof(user32_names)/sizeof(user32_names[0]));
    extra_n++;
}

static int resolve_all(void) {
    extra_init(); /* C10d */
    collect_defs();
    /* fix 2026-08-07 Gate-1: qcc CRT stub 硬编码 call *[data+8+8*i] 引用前 8 个 kernel32 槽
       (不产生符号引用) — 必须在布局前无条件预注册, 否则 IAT 为空 → call 0 崩 */
    if (k32_n < 8) { for (int i = k32_n; i < 8 && i < (int)(sizeof(k32_names)/sizeof(k32_names[0])); i++) k32_used[i] = i; if (k32_n < 8) k32_n = 8; }
    /* mingw CRT 依赖：__main（全局构造辅助）。若未定义则提供空 stub */
    {
        GSym *gm = gsym_add("__main");
        if (!gm->defined) {
            add_builtin_main();
            gm->obj = obj_n - 1;
            gm->sym = 0;
            gm->defined = 1;
        }
    }
    /* errno 变量: compat_prelude.h extern int errno → 提供唯一定义 (fix 2026-08-14 全量链接) */
    {
        GSym *ge = gsym_add("errno");
        if (!ge->defined) {
            add_builtin_errno();
            ge->obj = obj_n - 1;
            ge->sym = 0;
            ge->defined = 1;
        }
    }
    /* compiler_flags 变量: compat_prelude.h extern const char *compiler_flags → 提供唯一定义 */
    {
        GSym *gc = gsym_add("compiler_flags");
        if (!gc->defined) {
            add_builtin_compiler_flags();
            gc->obj = obj_n - 1;
            gc->sym = 0;
            gc->defined = 1;
        }
    }
    /* __qcc_exc_depth: 异常 试 深度计数器 → 提供唯一定义 */
    {
        GSym *gd = gsym_add("__qcc_exc_depth");
        if (!gd->defined) {
            add_builtin_exc_depth();
            gd->obj = obj_n - 1;
            gd->sym = 0;
            gd->defined = 1;
        }
    }
    /* qcc -c 内建 malloc/calloc 共享堆计数器: 多 .o 下提供唯一定义 */
    {
        GSym *gh = gsym_add("__qcc_heap_counter");
        if (!gh->defined) {
            add_builtin_heap_counter();
            gh->obj = obj_n - 1;
            gh->sym = 0;
            gh->defined = 1;
        }
    }
    add_builtin_bump(); /* C10e: _bump_top / _bump_set */
    add_builtin_divcheck(); /* C10g: __qcc_div_check64 */
    /* simple-ipc stubs: compat/simple-ipc/ 下的 win32.c 被 _git_all_objects.py 跳过, 链接缺 ipc_server_* 定义 (fix 2026-08-15) */
    add_builtin_ipc_stubs();
    add_builtin_regex_stubs();
    add_builtin_gettext_stub();
    int progress = 1;
    while (progress) {
        progress = 0;
        for (int oi = 0; oi < obj_n; oi++) {
            JObj *o = &objs[oi];
            for (int si = 0; si < o->nsym; si++) {
                JSym *s = &o->syms[si];
                if (s->sc == 2 && s->sec == 0) {
                    GSym *g = gsym_add(s->name);
                    if (!g->defined) {
                        int r = resolve_one(g);
                        if (r < 0) return -1;
                        if (r == 1) progress = 1;
                    }
                }
            }
        }
    }
    return 0;
}

/* ---------- 布局 ---------- */
#define OUT_TEXT 0
#define OUT_STR  1
#define OUT_DBL  2
#define OUT_RDAT 3
#define OUT_DATA 4
#define OUT_BSS  5
#define NUM_OUT  6

static uint8_t *out_data[NUM_OUT];
static int out_len[NUM_OUT];
static int out_cap[NUM_OUT];
static int data_rva_base;
static int total_stc_n;
static int bss_rva_base;      /* .bss 区（.data 节内）RVA */
static int crt_reserve = 0;   /* CRT stub 在 .text 尾部预留长度 */
static int g_sec_start[NUM_OUT]; /* 输出节偏移（layout 计算，write_pe 复用，fix 2026-08-07） */

static int gen_crt(uint8_t *buf, int base_off, int main_va); /* 前向声明 */

/* 计算 CRT stub 长度（固定长度；用假值生成一次即可） */
static int crt_stub_len(void) {
    uint8_t buf[4096];
    int saved_rva = data_rva_base;
    int saved_stc = total_stc_n;
    data_rva_base = 0x2000;
    total_stc_n = 0;
    int n = gen_crt(buf, 0, 0);
    data_rva_base = saved_rva;
    total_stc_n = saved_stc;
    return n;
}

static void out_append(int which, const uint8_t *p, int n) {
    if (n <= 0) return;
    if (out_len[which] + n > out_cap[which]) {
        int nc = out_cap[which] ? out_cap[which] * 2 : 4096;
        while (nc < out_len[which] + n) nc *= 2;
        out_data[which] = (uint8_t*)realloc(out_data[which], nc);
        out_cap[which] = nc;
    }
    memcpy(out_data[which] + out_len[which], p, n);
    out_len[which] += n;
}

/* 节对齐填充（fix 2026-08-07: gcc .rdata/.text/.bss 要求 32/64/128 对齐，movdqa 静态读依赖） */
static void out_pad(int which, int n) {
    static const uint8_t z[256] = {0};
    while (n > 0) { int k = n > 256 ? 256 : n; out_append(which, z, k); n -= k; }
}

static int classify(const char *name) {
    /* gcc 变体节名: .text.startup / .text.unlikely / .text$mn / .data$... / .rdata$zzz
       甲言 -c 对象: .rstr = .rdata$str, .rdbl = .rdata$dbl */
    if (!strncmp(name, ".text", 5)) return OUT_TEXT;
    if (!strcmp(name, ".rstr")) return OUT_STR;
    if (!strcmp(name, ".rdbl")) return OUT_DBL;
    if (!strncmp(name, ".rdata$str", 10)) return OUT_STR;
    if (!strncmp(name, ".rdata$dbl", 10)) return OUT_DBL;
    if (!strncmp(name, ".rdata", 6)) return OUT_RDAT;
    if (!strncmp(name, ".xdata", 6)) return OUT_RDAT; /* 异常展开信息 (fix 2026-08-07) */
    if (!strncmp(name, ".pdata", 6)) return OUT_RDAT; /* 异常处理函数表 (fix 2026-08-07: FTH 栈回溯依赖) */
    if (!strncmp(name, ".data", 5)) return OUT_DATA;
    if (!strncmp(name, ".bss", 4)) return OUT_BSS;
    return -1;
}

static void layout(void) {
    int glob_off[NUM_OUT] = {0, 0, 0, 0, 0, 0};
    int max_align[NUM_OUT] = {0, 0, 0, 0, 0, 0}; /* fix 2026-08-07: 每类输出节的最大对齐 */
    /* D-OBJ (2026-10-20): **合成对象**（CRT stub / thunk 预留）的节不是从文件解析的，
       其 vsize 字段从未赋值（0）。布局若直接用 vsize 会让这些节「不占位」⟹ 后续节覆盖
       CRT 桩 ⟹ 少 71 字节 + entry 偏移错 + 重链接产物启动即 0xC0000005。
       这里给所有节兜底：vsize < size 时按 size。 */
    for (int oi0 = 0; oi0 < obj_n; oi0++)
        for (int si0 = 0; si0 < objs[oi0].nsec; si0++)
            if (objs[oi0].secs[si0].vsize < objs[oi0].secs[si0].size)
                objs[oi0].secs[si0].vsize = objs[oi0].secs[si0].size;
    int data_base[MAX_OBJS]; /* D-OBJ: 每对象 `.data` 在本输出节里的基址（run 的 VirtualAddress 是**对象内**偏移） */
    for (int di = 0; di < MAX_OBJS; di++) data_base[di] = -1;
    for (int oi = 0; oi < obj_n; oi++) {
        JObj *o = &objs[oi];
        if (getenv("JYLD_DEBUG")) {
            for (int si = 0; si < o->nsec; si++)
                fprintf(stderr, "[dbg] obj%d sec %s size %d class %d\n", oi, o->secs[si].name, o->secs[si].size, classify(o->secs[si].name));
        }
        for (int si = 0; si < o->nsec; si++) {
            int which = classify(o->secs[si].name);
            o->sec_map[si] = which;
            if (which < 0) continue;
            /* fix 2026-08-07 Gate-1: 每节按 COFF 对齐放置。gcc 节内符号用 .balign 与节
               基址对齐；拼接不补齐会使 .rdata 的 16B 常量落在非 16 对齐地址 → movdqa 崩 */
            int need = o->secs[si].align; if (need < 1) need = 1;
            if (need > max_align[which]) max_align[which] = need;
            if (which == OUT_DATA && o->secs[si].va > 0) {
                /* D-OBJ (2026-10-20): qcc 的 `.data$N` run —— 节头 VirtualAddress 是**本对象内**偏移。
                   多 .o 合并时每个对象有独立 `.data` 空间，必须落到该对象的基址上（绝对不能当全局绝对偏移，
                   否则第二个 .o 的 run 会覆盖第一个 —— 实测 check_jyld_link_smoke 的 arch 用例当场变红）。 */
                int base = (data_base[oi] >= 0) ? data_base[oi] : glob_off[which];
                int hof = base + o->secs[si].va;
                if (hof + o->secs[si].size > out_len[which])
                    out_pad(which, hof + o->secs[si].size - out_len[which]);
                if (o->secs[si].data && o->secs[si].size > 0)
                    memcpy(out_data[which] + hof, o->secs[si].data, o->secs[si].size);
                o->secs[si].out_off = hof;
                if (hof + o->secs[si].size > glob_off[which]) glob_off[which] = hof + o->secs[si].size;
                if (o->secs[si].vsize > o->secs[si].size &&
                    hof + o->secs[si].vsize > out_len[which])
                    out_pad(which, hof + o->secs[si].vsize - out_len[which]);
                if (hof + o->secs[si].size > g_data_raw_end) g_data_raw_end = hof + o->secs[si].size;
                if (getenv("JYLD_DEBUG"))
                    fprintf(stderr, "[sec] obj%d %s HINT base=%d hof=%d size=%d vsize=%d\n",
                            oi, o->secs[si].name, base, hof, o->secs[si].size, o->secs[si].vsize);
                continue;
            }
            int off = (glob_off[which] + need - 1) & ~(need - 1);
            if (off > glob_off[which] && which != OUT_BSS) out_pad(which, off - glob_off[which]);
            o->secs[si].out_off = off;
            if (which == OUT_DATA && data_base[oi] < 0) data_base[oi] = off; /* 本对象 `.data` 基址 */
            if (oi == g_heap_obj && which == OUT_DATA) g_heap_counter_off = off;
            glob_off[which] = off + o->secs[si].vsize;
            if (which == OUT_BSS) {
                total_stc_n += (o->secs[si].vsize + 3) / 4;
            } else {
                if (o->secs[si].data && o->secs[si].size > 0)
                    out_append(which, o->secs[si].data, o->secs[si].size);
                /* D-OBJ: raw 之后的 [size, vsize) 是零尾 —— 只在布局里占位，缓冲区补零 */
                if (o->secs[si].vsize > o->secs[si].size)
                    out_pad(which, o->secs[si].vsize - o->secs[si].size);
            }
            if (which == OUT_DATA) {
                int end = off + o->secs[si].size;
                if (end > g_data_raw_end) g_data_raw_end = end;
            }
            if (getenv("JYLD_DEBUG"))
                fprintf(stderr, "[sec] obj%d %s which=%d off=%d size=%d vsize=%d glob=%d outlen=%d\n",
                        oi, o->secs[si].name, which, o->secs[si].out_off, o->secs[si].size,
                        o->secs[si].vsize, glob_off[which], out_len[which]);
        }
    }

    /* 预注册 k32 thunk (fix 2026-08-07 Gate-1): pass-2b 里才调 k32_thunk_idx 会晚于
       下面 out_len 预留计算 → k32_thunk_n 此刻=0 → 预留少 59*6 字节 → CRT/thunk 覆盖
       最后一个函数的尾部（final printf 的 WriteFile call 丢失 → 循环出口跳进 thunk 表崩） */
    for (int oi = 0; oi < obj_n; oi++) {
        JObj *o = &objs[oi];
        for (int si = 0; si < o->nsym; si++) {
            JSym *s = &o->syms[si];
            if (s->sec == 0) {
                GSym *g = gsym_add(s->name);
                if (g->defined && g->obj == -2) k32_thunk_idx(g->sym);
            }
        }
    }
    /* CRT stub 预留：追加到 .text 末尾（布局后生成），必须先计入尺寸 */
    /* 2026-11-03 D6 根治: 预留 = **真写入零字节** (out_pad) 而非 只加 out_len.
       原实现 只 `out_len[OUT_TEXT] += n` 不扩容 ⟹ 当文本量 ≥ 64 KiB（out_cap 恰好
       停在 65536）时，CRT 桩/ thunk 的后续写入越过分配边界，踩进紧邻的字符串缓冲
       （实锤 w_strlen1.o: out_len=65675 而 out_cap=65536，123 字节字符串被 thunk 覆盖，
       运行期把机器码当格式串打印）。out_pad 同时把预留区清零 ⟹ 未写满部分不再是
       未初始化堆字节。 */
    out_pad(OUT_TEXT, crt_reserve);
    /* msvcrt thunk 预留（每个直接调用的 libc 函数一个 jmp [IAT] = 6 字节） */
    out_pad(OUT_TEXT, msvcrt_direct_n * 6);
    for (int li = 0; li < extra_n; li++) out_pad(OUT_TEXT, extras[li].direct_n * 6); /* C10d */
    /* kernel32 thunk 预留 (fix 2026-08-07: gcc 地址引用/直接 call 需 jmp [IAT]) */
    out_pad(OUT_TEXT, k32_thunk_n * 6);

    /* 只读数据节按最大节对齐（movdqa/movaps 要求）；写入时补填充。
       可写 .data（初始化）与 .bss 放 .data 节（IAT 保留区 0x140 之后）。
       fix 2026-08-07: .rdata 节需 32 对齐（gcc COFF 对齐位 = 0x6），基址不足则
       节内 .balign 16 的常量落错位 → movdqa 崩。 */
    int aso = max_align[OUT_STR] < 16 ? 16 : max_align[OUT_STR];
    int ado = max_align[OUT_DBL] < 16 ? 16 : max_align[OUT_DBL];
    int ard = max_align[OUT_RDAT] < 16 ? 16 : max_align[OUT_RDAT];
    int sec_start[NUM_OUT];
    sec_start[OUT_TEXT] = 0;
    sec_start[OUT_STR] = (sec_start[OUT_TEXT] + out_len[OUT_TEXT] + aso - 1) & ~(aso - 1);
    sec_start[OUT_DBL] = (sec_start[OUT_STR] + out_len[OUT_STR] + ado - 1) & ~(ado - 1);
    sec_start[OUT_RDAT] = (sec_start[OUT_DBL] + out_len[OUT_DBL] + ard - 1) & ~(ard - 1);
    for (int w = 0; w < NUM_OUT; w++) g_sec_start[w] = sec_start[w]; /* fix 2026-08-07: write_pe 必须与布局一致 */

    int text_total = sec_start[OUT_RDAT] + out_len[OUT_RDAT];
    g_text_total = text_total;
    data_rva_base = (0x1000 + text_total + 4095) & ~4095;
    if (data_rva_base < 0x2000) data_rva_base = 0x2000;

    /* 导入区布局 (fix 2026-08-07 Gate-1: kernel32 动态槽):
       0x08 kernel32 IAT | term | kernel32 ILT | term |
       0x98 kernel32 desc | 0xAC msvcrt desc | 0xC0 terminator |
       0xD4 kernel32 hint/names(k32_n) | "kernel32.dll" |
       msvcrt hint/names | "msvcrt.dll" | msvcrt IAT | msvcrt ILT
       kernel32 IAT 固定 @0x08 (resolved_va = data+8+8*sym), ILT 紧随其后 */
    {
        /* 布局: 0x08 kernel32 IAT | term | ILT | term | desc(k32) | desc(msvcrt) | term |
           kernel32 hint/names | "kernel32.dll" | msvcrt hint/names | "msvcrt.dll" | msvcrt IAT | ILT
           (fix 2026-08-07: 62 槽时 IAT/ILT 延伸至 ~0x3F0, desc/hint 必须后移避免被覆盖) */
        k32_ilt = 0x08 + k32_n * 8 + 8;
        kdesc_off = k32_ilt + k32_n * 8 + 8;
        /* C10d (2026-09-17) 修正: desc **紧凑分配** — 未使用的库不占位。
           原固定分配 (mdesc_off = kdesc_off+20) 在 msvcrt_n==0 时留下全 0 desc ⟹ loader 视作 terminator
           ⟹ 其后 extras 的 desc 被忽略 ⟹ IAT 未填充 ⟹ 调用崩 (0xC0000005, PE dump 实证)。 */
        int dc10d = kdesc_off + 20;
        mdesc_off = dc10d;
        if (msvcrt_n > 0) dc10d += 20;
        for (int li = 0; li < extra_n; li++) { extras[li].desc_off = dc10d; dc10d += 20; }
        int khint = dc10d + 20; /* + terminator desc */
        for (int s = 0; s < k32_n; s++) { k32_off[s] = khint; khint += 2 + (int)strlen(k32_names[k32_used[s]]) + 1; }
        k32_dll_off = khint;
        int mhint = khint + 13; /* "kernel32.dll\0" */
        int mhint_end = mhint;
        for (int s = 0; s < msvcrt_n; s++)
            mhint_end += 2 + (int)strlen(msvcrt_names[msvcrt_used[s]]) + 1;
        int mdll = mhint_end;
        int miat = (mdll + 11 + 7) & ~7; /* "msvcrt.dll\0" 后 8 对齐 (fix 2026-08-07: 原 miat=mdll+11 奇数地址, IAT 槽错位; loader 能处理但 x64 惯例应 8 对齐) */
        int milt = miat + msvcrt_n * 8 + 8; /* +8: IAT 终止 0 槽 (fix 2026-08-22 t48: msvcrt IAT/ILT 缺终止符 → loader 读越界到 out_data → STATUS_ENTRYPOINT_NOT_FOUND) */
        int mend = milt + msvcrt_n * 8 + 8; /* +8: ILT 终止 0 槽 */
        msvcrt_iat_off = miat;
        msvcrt_end = (mend + 15) & ~15;
        /* C10d: 附加库区 */
        {
            int xh = mend; /* extras hint/dll 排在 msvcrt hint/dll 之后 (desc 已在上面紧凑分配) */
            for (int li = 0; li < extra_n; li++) {
                ExtraLib *e = &extras[li]; e->hint_off = xh;
                for (int s = 0; s < e->n; s++) xh += 2 + (int)strlen(e->names[e->used[s]]) + 1;
            }
            for (int li = 0; li < extra_n; li++) {
                ExtraLib *e = &extras[li]; e->dll_off = xh; xh += (int)strlen(e->dll) + 1;
            }
            extra_direct_total = 0;
            for (int li = 0; li < extra_n; li++) {
                ExtraLib *e = &extras[li];
                int xi2 = (xh + 7) & ~7; e->iat_off = xi2; e->ilt_off = xi2 + e->n * 8 + 8;
                xh = e->ilt_off + e->n * 8 + 8;
                extra_direct_total += e->direct_n;
            }
            extra_end = (xh + 15) & ~15;
        }
    }

    int out_base[NUM_OUT];
    out_base[OUT_TEXT] = 0x1000;
    out_base[OUT_STR] = 0x1000 + sec_start[OUT_STR];
    out_base[OUT_DBL] = 0x1000 + sec_start[OUT_DBL];
    out_base[OUT_RDAT] = 0x1000 + sec_start[OUT_RDAT];
    if (extra_end > msvcrt_end) msvcrt_end = extra_end; /* C10d */
    out_base[OUT_DATA] = data_rva_base + msvcrt_end;
    { int abss = max_align[OUT_BSS] < 16 ? 16 : max_align[OUT_BSS]; /* fix 2026-08-07: .bss 128 对齐（COFF 位 0x8） */
      out_base[OUT_BSS] = (data_rva_base + msvcrt_end + out_len[OUT_DATA] + abss - 1) & ~(abss - 1); }
    bss_rva_base = out_base[OUT_BSS];
    fprintf(stderr, "[BSS!] data_rva_base=%x msvcrt_end=%x outdata=%d abss=%d -> bss=%x\n", data_rva_base, msvcrt_end, out_len[OUT_DATA], (max_align[OUT_BSS] < 16 ? 16 : max_align[OUT_BSS]), bss_rva_base);
    if (getenv("JYLD_DBG_HEAP")) fprintf(stderr, "[LY] data_rva_base=%x gco=%d\n", data_rva_base, g_heap_counter_off);
    fprintf(stderr, "[LY!] data_rva_base=%x bss_rva_base=%x outdata=%d outbss=%d gco=%d gtext=%d outdataptr=%p\n", data_rva_base, bss_rva_base, out_len[OUT_DATA], out_len[OUT_BSS], g_heap_counter_off, g_text_total, (void*)out_data[OUT_DATA]);
    if (g_heap_counter_off >= 0 && out_data[OUT_DATA]) {
        long long heap_va = 0x400000LL + bss_rva_base + out_len[OUT_BSS] + 2560; /* fix 2026-08-15: 漏加 argv/token 区 2560 → malloc 堆起点落在 argv[0] → git_setup_gettext 的 calloc 清空 argv → cmd_main 读 argv[1]=NULL 崩溃 */
        heap_va = (heap_va + 7) & ~7LL;
        printf("[HV!] heap_va=%llx bss_rva_base=%x outbss=%d gco=%d outdatanull=%d\n", heap_va, bss_rva_base, out_len[OUT_BSS], g_heap_counter_off, out_data[OUT_DATA] == NULL);
        w8_at(out_data[OUT_DATA] + g_heap_counter_off, heap_va);
    }
    /* 2026-10-19 (D-OBJ-LINK 根治): 对象**自带** `__qcc_heap_counter` (普通静态槽, 4 字节) 时,
       合成对象 路径 (g_heap_counter_off) 不生效 ⟹ 计数器 恒 0 ⟹ 链接产物首次 malloc 写地址 0 = 段错误。
       这里按符号定位 (节 out_off + 符号 value), 用 **链接期** 堆基址 回填 4 字节。 */
    {
        long long heap_va2 = 0x400000LL + bss_rva_base + out_len[OUT_BSS] + 2560;
        heap_va2 = (heap_va2 + 7) & ~7LL;
        for (int oi3 = 0; oi3 < obj_n; oi3++) {
            JObj *o3 = &objs[oi3];
            for (int k3 = 0; k3 < o3->nsym; k3++) {
                if (o3->syms[k3].sc != 2) continue;
                if (strcmp(o3->syms[k3].name, "__qcc_heap_counter") != 0) continue;
                int s3 = o3->syms[k3].sec;
                if (s3 < 1 || s3 > o3->nsec) continue;
                if (o3->sec_map[s3 - 1] != OUT_DATA) continue;
                long off3 = (long)o3->secs[s3 - 1].out_off + o3->syms[k3].value;
                if (off3 < 0) continue;
                if (off3 + 4 > out_len[OUT_DATA]) { /* D-OBJ: 计数器落在最后 run 之后（纯零区）也要能回填 */
                    int need2 = (int)off3 + 4 - out_len[OUT_DATA];
                    out_pad(OUT_DATA, need2);
                }
                uint32_t hv3 = (uint32_t)heap_va2;
                g_self_heap = 1;
                memcpy(out_data[OUT_DATA] + off3, &hv3, 4);
                fprintf(stderr, "[HV!] patched __qcc_heap_counter @%ld = %x\n", off3, hv3);
            }
        }
    }
    /* .pdata 异常表 RVA (fix 2026-08-07) */
    g_pdata_rva = 0; g_pdata_len = 0;
    for (int oi2 = 0; oi2 < obj_n; oi2++) {
        JObj *o2 = &objs[oi2];
        for (int si2 = 0; si2 < o2->nsec; si2++) {
            if (o2->sec_map[si2] == OUT_RDAT && !strncmp(o2->secs[si2].name, ".pdata", 6)) {
                if (g_pdata_rva == 0) g_pdata_rva = out_base[OUT_RDAT] + o2->secs[si2].out_off;
                g_pdata_len += o2->secs[si2].size;
            }
        }
    }

    /* 第一遍：所有对象节 RVA */
    for (int oi = 0; oi < obj_n; oi++) {
        JObj *o = &objs[oi];
        for (int si = 0; si < o->nsec; si++) {
            int which = o->sec_map[si];
            if (which >= 0) o->secs[si].rva = out_base[which] + o->secs[si].out_off;
        }
    }
    /* 第二遍 a：先解析所有"定义符号"（节内/绝对），供未定义引用读取 */
    for (int oi = 0; oi < obj_n; oi++) {
        JObj *o = &objs[oi];
        for (int si = 0; si < o->nsym; si++) {
            JSym *s = &o->syms[si];
            if (s->sec > 0 && s->sec <= o->nsec) {
                s->resolved_va = 0x400000LL + o->secs[s->sec - 1].rva + s->value;
            } else if (s->sec == -1) {
                s->resolved_va = s->value;
            }
            if (getenv("JYLD_DEBUG") && oi == 1)
                fprintf(stderr, "[dbg] sym %s sec=%d sc=%d value=%d rva=%llx\n",
                        s->name, s->sec, s->sc, s->value, s->resolved_va);
            if (getenv("JYLD_DBG_HEAP") && !strcmp(s->name, "__qcc_heap_counter"))
                fprintf(stderr, "[HEAP] DEF oi=%d sym=%d sec=%d rva=%llx (data_rva_base=%x outoff=%d outlen=%d)\n", oi, si, s->sec, s->resolved_va, data_rva_base, o->secs[s->sec-1].out_off, o->secs[s->sec-1].size);
            if (getenv("JYLD_DEBUG") && oi == 0)
                fprintf(stderr, "[dbg0] sec %d name %s out_off %d size %d\n",
                        si, o->secs[si].name, o->secs[si].out_off, o->secs[si].size);
        }
    }
    /* 第二遍 b：再解析所有"未定义引用"（此时所有定义符号已就绪） */
    for (int oi = 0; oi < obj_n; oi++) {
        JObj *o = &objs[oi];
        for (int si = 0; si < o->nsym; si++) {
            JSym *s = &o->syms[si];
            if (s->sec == 0) {
                GSym *g = gsym_add(s->name);
                if (g->defined && g->obj >= 0) {
                    s->resolved_va = objs[g->obj].syms[g->sym].resolved_va;
                    if (getenv("JYLD_DBG_HEAP") && !strcmp(s->name, "__qcc_heap_counter"))
                        fprintf(stderr, "[HEAP] REF oi=%d -> def obj=%d sym=%d va=%llx\n", oi, g->obj, g->sym, s->resolved_va);
                } else if (g->defined && g->obj == -2) {
                    k32_thunk_idx(g->sym); /* fix 2026-08-07: 记录需要 thunk 的 kernel32 槽 */
                    s->resolved_va = 0x400000LL + data_rva_base + 8 + 8LL * g->sym;
                } else if (g->defined && g->obj <= -4) {
                    ExtraLib *e = &extras[-4 - g->obj]; /* C10d */
                    s->resolved_va = 0x400000LL + data_rva_base + e->iat_off + 8LL * g->sym;
                } else if (g->defined && g->obj == -3) {
                    /* msvcrt: __imp_X → IAT 槽；X → thunk（jmp [IAT]） */
                    int slot = g->sym;
                    int is_imp = (s->name[0]=='_'&&s->name[1]=='_'&&s->name[2]=='i'&&s->name[3]=='m'&&s->name[4]=='p'&&s->name[5]=='_');
                    if (is_imp) {
                        s->resolved_va = 0x400000LL + data_rva_base + msvcrt_iat_off + 8LL * slot;
                    } else {
                        /* fix 2026-08-07: X (direct call) 也暂存 IAT 槽 — thunk 地址在 apply_relocs 统一计算 (crt_reserve 此时未定) */
                        s->resolved_va = 0x400000LL + data_rva_base + msvcrt_iat_off + 8LL * slot;
                    }
                } else {
                    s->resolved_va = 0;
                }
                if (getenv("JYLD_DEBUG") && s->resolved_va == 0)
                    fprintf(stderr, "[dbg] unresolved ref %s (gsym defined=%d obj=%d sym=%d)\n",
                            s->name, g->defined, g->obj, g->sym);
            }
            /* sec != 0 的符号已由 2a 解析，勿动 */
        }
    }
}

/* ---------- 重定位 ---------- */
static void apply_relocs(void) {
    for (int oi = 0; oi < obj_n; oi++) {
        JObj *o = &objs[oi];
        for (int si = 0; si < o->nsec; si++) {
            int which = o->sec_map[si];
            if (which < 0) continue;
            if (which == OUT_BSS) continue; /* .bss 无内容无重定位 */
            int base = o->secs[si].rva;
            for (int ri = 0; ri < o->nrel[si]; ri++) {
                JRel *r = &o->rels[o->rel_off[si] + ri];
                if (r->sym >= o->raw_nsym) continue;
                int csym = o->sym_remap[r->sym];
                if (csym < 0 || csym >= o->nsym) continue;
                long long target = o->syms[csym].resolved_va;
                /* 导入符号重定向到 thunk (jmp [IAT]) — gcc 直接 call/取址需要可执行地址。
                   __imp_X 引用不重定向 (fix 2026-08-07 Gate-1): qcc 的 call *[rip+X] 是
                   间接调用 — disp 必须指向 IAT 槽(数据), 重定向到 thunk 后 CPU 把 thunk 的
                   FF 25 指令字节当指针解引用 → 跳垃圾地址崩 (0x...25FF) */
                const char *rsym_name = o->syms[csym].name;
                int is_imp_ref = (rsym_name[0]=='_' && rsym_name[1]=='_' && rsym_name[2]=='i' && rsym_name[3]=='m' && rsym_name[4]=='p' && rsym_name[5]=='_');
                if (!is_imp_ref && target >= 0x400000LL + data_rva_base + 8 && target < 0x400000LL + data_rva_base + 8 + 8LL * k32_n) {
                    int slot = (int)((target - (0x400000LL + data_rva_base + 8)) / 8);
                    int tk = k32_thunk_idx(slot);
                    int th_off = (out_len[OUT_TEXT] - k32_thunk_n * 6 - extra_direct_total * 6) + tk * 6; /* C10d */
                    target = 0x400000LL + 0x1000 + th_off;
                } else if (!is_imp_ref && target >= 0x400000LL + data_rva_base + msvcrt_iat_off &&
                           target < 0x400000LL + data_rva_base + msvcrt_iat_off + 8LL * msvcrt_n) {
                    int slot = (int)((target - (0x400000LL + data_rva_base + msvcrt_iat_off)) / 8);
                    int d = msvcrt_is_direct_slot(slot);
                    if (d >= 0) { /* 直接调用的 libc 函数 → thunk */
                        int th_off = (out_len[OUT_TEXT] - msvcrt_direct_n * 6 - k32_thunk_n * 6 - extra_direct_total * 6) + d * 6; /* C10d */
                        target = 0x400000LL + 0x1000 + th_off;
                    }
                }
                else if (!is_imp_ref && extra_n > 0) { /* C10d: 附加库 thunk */
                    int acc = 0;
                    for (int li = 0; li < extra_n; li++) {
                        ExtraLib *e = &extras[li];
                        long long biat = 0x400000LL + data_rva_base + e->iat_off;
                        if (target >= biat && target < biat + 8LL * e->n) {
                            int slot = (int)((target - biat) / 8);
                            int d = extra_is_direct_slot(e, slot);
                            if (d >= 0) {
                                int th_off = (out_len[OUT_TEXT] - msvcrt_direct_n * 6 - k32_thunk_n * 6
                                              - extra_direct_total * 6) + (acc + d) * 6;
                                target = 0x400000LL + 0x1000 + th_off;
                            }
                            break;
                        }
                        acc += e->direct_n;
                    }
                }
                if (getenv("JYLD_DEBUG"))
                    fprintf(stderr, "[dbg] reloc %s+%#x -> raw=%d csym=%d (%s) target=%llx type=%#x\n",
                            o->secs[si].name, r->va, r->sym, csym, o->syms[csym].name, target, r->type);
                int site = base + r->va;
                uint8_t *at = out_data[which] + o->secs[si].out_off + r->va;
                int addend = (int)r4(at);
                if (getenv("JYLD_DEBUG") && (csym >= 0 && !strcmp(o->syms[csym].name, "files_ref_iterator_vtable")))
                    fprintf(stderr, "[VTB] ref to vtable: sec=%d value=0x%x resolved=0x%llx site=0x%x type=0x%x\n",
                            o->syms[csym].sec, o->syms[csym].value, target, site, r->type);
                if (getenv("JYLD_DEBUG") && (csym >= 0 && !strcmp(o->syms[csym].name, "files_ref_iterator_advance")))
                    fprintf(stderr, "[VTDBG] %s adv: sym sec=%d value=0x%x secs_rva=0x%llx resolved=0x%llx\n",
                            o->filename, o->syms[csym].sec, o->syms[csym].value, (long long)(o->syms[csym].sec > 0 ? o->secs[o->syms[csym].sec-1].rva : 0), target);
                switch (r->type) {
                    case 0x0000: /* ABSOLUTE: 值 += 目标 RVA (.pdata BeginAddress/UnwindInfoAddress, fix 2026-08-07) */
                        w4_at(at, addend + (int)(target - 0x400000LL));
                        break;
                    case 0x0004: /* REL32 */
                        w4_at(at, (int)(target + addend - (0x400000LL + site + 4)));
                        break;
                    case 0x0005: case 0x0006: case 0x0007: case 0x0008: case 0x0009: /* REL32_1..5 */
                        w4_at(at, (int)(target + addend - (0x400000LL + site + 4 + (r->type - 0x0004))));
                        break;
                    case 0x0002: /* ADDR32 */
                        w4_at(at, (int)(target + addend));
                        if (getenv("JYLD_DEBUG") && (csym >= 0 && !strcmp(o->syms[csym].name, "files_ref_iterator_advance")))
                            fprintf(stderr, "[VTW] wrote 0x%x at out_data[%d]+0x%llx (sec %s)\n", (int)(target + addend), which, (unsigned long long)(o->secs[si].out_off + r->va), o->secs[si].name);
                        break;
                    case 0x0001: /* ADDR64 */
                        w8_at(at, target + addend);
                        break;
                    case 0x0003: /* ADDR32NB */
                        w4_at(at, (int)(target + addend - 0x400000LL));
                        break;
                    default:
                        fprintf(stderr, "jyld: %s: unsupported reloc 0x%X in %s+0x%X\n",
                                o->filename, r->type, o->secs[si].name, r->va);
                        fprintf(stderr, "       hint: compile C with -fno-asynchronous-unwind-tables\n");
                        exit(1);
                }
            }
        }
    }
}

/* ---------- CRT stub（移植 qcc emit_crt_stub，自切栈 + argv 简化） ---------- */
static void cr_mov_ri(uint8_t *b, int *p, int reg, int imm) {
    if (reg < 8) { b[(*p)++] = 0xB8 + reg; }
    else { b[(*p)++] = 0x41; b[(*p)++] = 0xB8 + (reg - 8); }
    b[(*p)++]=imm&0xFF; b[(*p)++]=imm>>8&0xFF; b[(*p)++]=imm>>16&0xFF; b[(*p)++]=imm>>24&0xFF;
}
static void cr_mov_rr64(uint8_t *b, int *p, int d, int s) {
    /* 89 /r: modrm.reg = 源, modrm.rm = 目的；REX.R 扩展源, REX.B 扩展目的 */
    int rex = 0x48;
    if (s >= 8) rex |= 0x04;
    if (d >= 8) rex |= 0x01;
    b[(*p)++] = rex;
    b[(*p)++] = 0x89;
    b[(*p)++] = 0xC0 | ((s & 7) << 3) | (d & 7);
}
static void cr_sub_rsp(uint8_t *b, int *p, int imm) {
    b[(*p)++]=0x48; b[(*p)++]=0x81; b[(*p)++]=0xEC;
    b[(*p)++]=imm&0xFF; b[(*p)++]=imm>>8&0xFF; b[(*p)++]=imm>>16&0xFF; b[(*p)++]=imm>>24&0xFF;
}
static void cr_add_rsp(uint8_t *b, int *p, int imm) {
    b[(*p)++]=0x48; b[(*p)++]=0x81; b[(*p)++]=0xC4;
    b[(*p)++]=imm&0xFF; b[(*p)++]=imm>>8&0xFF; b[(*p)++]=imm>>16&0xFF; b[(*p)++]=imm>>24&0xFF;
}
static void cr_call_iat(uint8_t *b, int *p, int disp) {
    b[(*p)++]=0xFF; b[(*p)++]=0x15;
    b[(*p)++]=disp&0xFF; b[(*p)++]=disp>>8&0xFF; b[(*p)++]=disp>>16&0xFF; b[(*p)++]=disp>>24&0xFF;
}
static void cr_call_rel(uint8_t *b, int *p, int rel) {
    b[(*p)++]=0xE8;
    b[(*p)++]=rel&0xFF; b[(*p)++]=rel>>8&0xFF; b[(*p)++]=rel>>16&0xFF; b[(*p)++]=rel>>24&0xFF;
}
static void cr_jz_rel(uint8_t *b, int *p, int rel) { /* 0F 84 rel32 */
    b[(*p)++]=0x0F; b[(*p)++]=0x84;
    b[(*p)++]=rel&0xFF; b[(*p)++]=rel>>8&0xFF; b[(*p)++]=rel>>16&0xFF; b[(*p)++]=rel>>24&0xFF;
}
static void cr_jmp_rel(uint8_t *b, int *p, int rel) { /* E9 rel32 */
    b[(*p)++]=0xE9;
    b[(*p)++]=rel&0xFF; b[(*p)++]=rel>>8&0xFF; b[(*p)++]=rel>>16&0xFF; b[(*p)++]=rel>>24&0xFF;
}
static void cr_mov_rr32(uint8_t *b, int *p, int d, int s) { /* 8B /r: mov r32d, r/m32d — reg=目的, rm=源 */
    int rex = 0;
    if (d >= 8) rex |= 0x04;
    if (s >= 8) rex |= 0x01;
    if (rex) b[(*p)++] = 0x40 | rex;
    b[(*p)++] = 0x8B;
    b[(*p)++] = 0xC0 | ((d & 7) << 3) | (s & 7);
}
static void cr_test_rr32(uint8_t *b, int *p, int r) { /* 85 C0|r<<3|r: test r32d, r32d */
    b[(*p)++] = 0x85;
    b[(*p)++] = 0xC0 | ((r & 7) << 3) | (r & 7);
}
static void cr_cmp_ri8(uint8_t *b, int *p, int r, int imm) { /* 83 F8|r imm8: cmp r32d, imm8 */
    if (r < 8) { b[(*p)++] = 0x83; b[(*p)++] = 0xF8 + r; b[(*p)++] = imm; }
    else { b[(*p)++] = 0x41; b[(*p)++] = 0x83; b[(*p)++] = 0xF8 + (r - 8); b[(*p)++] = imm; }
}
static void cr_movzx_sib(uint8_t *b, int *p) { /* 43 0F B6 04 1A: movzx eax, byte [r10+r11] */
    b[(*p)++]=0x43; b[(*p)++]=0x0F; b[(*p)++]=0xB6; b[(*p)++]=0x04; b[(*p)++]=0x1A;
}
static void cr_store_byte_m13_cl(uint8_t *b, int *p) { /* 41 88 4D 00: mov byte [r13], cl */
    b[(*p)++]=0x41; b[(*p)++]=0x88; b[(*p)++]=0x4D; b[(*p)++]=0x00;
}
static void cr_store_byte0_m13(uint8_t *b, int *p) { /* 41 C6 45 00 00: mov byte [r13], 0 */
    b[(*p)++]=0x41; b[(*p)++]=0xC6; b[(*p)++]=0x45; b[(*p)++]=0x00; b[(*p)++]=0x00;
}
static void cr_store_qword_argv(uint8_t *b, int *p) { /* 4F 89 04 F4: mov [r12+r14*8], r8 */
    b[(*p)++]=0x4F; b[(*p)++]=0x89; b[(*p)++]=0x04; b[(*p)++]=0xF4;
}
static void cr_inc_r11(uint8_t *b, int *p) { b[(*p)++]=0x41; b[(*p)++]=0xFF; b[(*p)++]=0xC3; }
static void cr_inc_r13(uint8_t *b, int *p) { b[(*p)++]=0x41; b[(*p)++]=0xFF; b[(*p)++]=0xC5; }
static void cr_inc_r14(uint8_t *b, int *p) { b[(*p)++]=0x41; b[(*p)++]=0xFF; b[(*p)++]=0xC6; }
static void cr_mov_rax_r8(uint8_t *b, int *p) { b[(*p)++]=0x4C; b[(*p)++]=0x89; b[(*p)++]=0xC0; } /* mov rax, r8 */


/* 生成 _入口 stub。base_off = stub 在 .text 输出节中的起始偏移（RIP 计算用） */
static int gen_crt(uint8_t *buf, int base_off, int main_va) {
    int p = 0;
    /* argv/token 区必须在初始化 .data 内容和 .bss 槽之后（勿覆盖 .data 变量！） */
    int argv_va = 0x400000 + bss_rva_base + 4 * total_stc_n;
    /* 指令地址 = 0x1000 + base_off + p */
    int ia = 0x1000 + base_off;

    cr_mov_rr64(buf, &p, 15, 4);           /* r15 = rsp */
    cr_mov_ri(buf, &p, 12, argv_va);       /* r12 = &argv[0] */
    cr_mov_ri(buf, &p, 13, argv_va + 512); /* r13 = token area */
    buf[p++]=0x48; buf[p++]=0x83; buf[p++]=0xE4; buf[p++]=0xF0; /* and rsp,-16 */
    cr_sub_rsp(buf, &p, 32);
    cr_call_iat(buf, &p, (data_rva_base + 8 + 8*7) - (ia + p + 6)); /* GetCommandLineA */
    cr_add_rsp(buf, &p, 32);
    cr_mov_rr64(buf, &p, 10, 0);           /* r10 = cmdline */
    cr_mov_rr64(buf, &p, 4, 15);           /* rsp = r15 */
    /* 完整 argv 解析（移植 qcc emit_crt_stub）：GetCommandLineA → 空格分割 → argc/argv */
    cr_mov_ri(buf, &p, 11, 0);             /* r11 = i (scan idx) */
    cr_mov_ri(buf, &p, 14, 0);             /* r14 = argc */
    cr_mov_ri(buf, &p, 9, 0);              /* r9 = in-quote flag (fix 2026-08-19: argv 引号支持 — 原只空格分割, git commit -m "first commit" 拆错; 用 r9 非 r15 — r15 保存 loader rsp 调用 main 前恢复) */
    int lab[10];
    for (int li = 0; li < 10; li++) lab[li] = -1;
    int bf[16][2]; int bf_n = 0;           /* 回填: {disp位置, label} */
    #define BF_JZ(l) { cr_jz_rel(buf, &p, 0); bf[bf_n][0] = p - 4; bf[bf_n][1] = (l); bf_n++; }
    #define BF_JMP(l) { cr_jmp_rel(buf, &p, 0); bf[bf_n][0] = p - 4; bf[bf_n][1] = (l); bf_n++; }

    lab[0] = p; /* L_outer: */
    cr_movzx_sib(buf, &p);                 /* movzx eax, byte [r10+r11] */
    cr_mov_rr32(buf, &p, 1, 0);            /* mov ecx, eax */
    cr_test_rr32(buf, &p, 1);              /* test ecx, ecx */
    BF_JZ(6);                              /* jz L_done */
    cr_cmp_ri8(buf, &p, 1, 0x20);          /* cmp ecx, ' ' */
    BF_JZ(5);                              /* jz L_skip */
    cr_cmp_ri8(buf, &p, 1, 0x22);          /* cmp ecx, '"' */
    BF_JZ(7);                              /* jz L_qstart */
    cr_mov_rr64(buf, &p, 8, 13);           /* r8 = token_start (r13) */
    lab[1] = p; /* L_copy: */
    cr_movzx_sib(buf, &p);
    cr_mov_rr32(buf, &p, 1, 0);
    cr_test_rr32(buf, &p, 1);
    BF_JZ(3);                              /* jz L_end_n */
    cr_cmp_ri8(buf, &p, 1, 0x22);          /* cmp ecx, '"' */
    BF_JZ(8);                              /* jz L_quote */
    cr_cmp_ri8(buf, &p, 1, 0x20);          /* cmp ecx, ' ' */
    BF_JZ(9);                              /* jz L_spc */
    cr_store_byte_m13_cl(buf, &p);         /* mov byte [r13], cl */
    cr_inc_r11(buf, &p);
    cr_inc_r13(buf, &p);
    BF_JMP(1);                             /* jmp L_copy */
    lab[7] = p; /* L_qstart: 引号 token 起点 — 跳过 "，置 in-quote=1 */
    cr_inc_r11(buf, &p);                   /* skip " */
    cr_mov_ri(buf, &p, 9, 1);              /* in-quote = 1 */
    cr_mov_rr64(buf, &p, 8, 13);           /* r8 = token_start */
    BF_JMP(1);                             /* jmp L_copy */
    lab[8] = p; /* L_quote: 翻转引号状态 — 跳过 "，不写入 token */
    cr_inc_r11(buf, &p);                   /* skip " */
    buf[p++]=0x41; buf[p++]=0x83; buf[p++]=0xF1; buf[p++]=0x01; /* xor r9d, 1 */
    BF_JMP(1);                             /* jmp L_copy */
    lab[9] = p; /* L_spc: 引号内空格复制, 引号外结束 token */
    cr_cmp_ri8(buf, &p, 9, 0);             /* cmp r9d, 0 */
    BF_JZ(2);                              /* jz L_end_s */
    cr_store_byte_m13_cl(buf, &p);         /* 引号内空格: 复制 */
    cr_inc_r11(buf, &p);
    cr_inc_r13(buf, &p);
    BF_JMP(1);                             /* jmp L_copy */
    lab[2] = p; /* L_end_s: */
    cr_store_byte0_m13(buf, &p);           /* mov byte [r13], 0 */
    cr_inc_r13(buf, &p);
    cr_inc_r11(buf, &p);
    BF_JMP(4);                             /* jmp L_rec */
    lab[3] = p; /* L_end_n: */
    cr_store_byte0_m13(buf, &p);
    lab[4] = p; /* L_rec: */
    cr_store_qword_argv(buf, &p);          /* mov [r12+r14*8], r8 */
    cr_inc_r14(buf, &p);
    BF_JMP(0);                             /* jmp L_outer */
    lab[5] = p; /* L_skip: */
    cr_inc_r11(buf, &p);
    BF_JMP(0);                             /* jmp L_outer */
    lab[6] = p; /* L_done: */
    for (int bi = 0; bi < bf_n; bi++) {    /* 回填内部跳转 */
        int target = lab[bf[bi][1]];
        int rel = target - (bf[bi][0] + 4);
        w4_at(buf + bf[bi][0], rel);
    }
    (void)cr_mov_rax_r8;

    /* Win64: rcx=argc, rdx=argv */
    cr_mov_rr64(buf, &p, 1, 14);           /* rcx = argc (r14) */
    cr_mov_rr64(buf, &p, 2, 12);           /* rdx = &argv[0] (r12) */
    cr_mov_rr64(buf, &p, 4, 15);           /* rsp = r15 */
    buf[p++]=0x48; buf[p++]=0x83; buf[p++]=0xE4; buf[p++]=0xF0; /* and rsp,-16 */
    cr_sub_rsp(buf, &p, 32);
    cr_call_rel(buf, &p, main_va - (0x400000 + ia + p + 5)); /* call main */
    cr_add_rsp(buf, &p, 32);
    buf[p++]=0x48; buf[p++]=0x83; buf[p++]=0xE4; buf[p++]=0xF0; /* and rsp,-16 */
    buf[p++]=0x48; buf[p++]=0x89; buf[p++]=0xC1; /* mov rcx, rax */
    cr_call_iat(buf, &p, (data_rva_base + 8 + 8*6) - (ia + p + 6)); /* ExitProcess */
    buf[p++]=0xF4; /* hlt */
    return p;
}

/* ---------- write_pe（移植 qcc） ---------- */
static void write_pe(FILE *f, int entry_rva) {
    int text_rva = 0x1000;
    int text_total = g_text_total;
    int text_size = (text_total + 4095) & ~4095;
    if (text_size < 512) text_size = 512;
    int need = data_rva_base - text_rva;
    if (getenv("JYLD_DBG_HEAP")) fprintf(stderr, "[WP] g_text_total=%d text_size=%x data_rva_base=%x need=%x\n", text_total, text_size, data_rva_base, need);
    if (text_size < need) text_size = need;
    int text_foff = 0x200;
    int data_rva = data_rva_base;
    /* 2026-10-20 (D-OBJ): 虚拟尺寸 必须 覆盖 静态区 + .bss + 堆起点（.bss 与 堆 都 嵌在 .data 的
       虚拟跨度 内，PE 只有 .text/.data 两节）；文件 raw 尺寸 只到 **真实有内容** 的上界。 */
    /* D-OBJ-LINK 根治 (2026-10-20 · gdb 实测): 运行时**堆基址** = 0x400000 + bss_rva_base，
       它必须 (a) 落在 SizeOfImage 之内、(b) **不与 .data 的虚拟跨度重叠**。
       曾经的两种错法都实测崩：
         · 旧版 data_vsize=0x5000000 ⟹ 堆在 image 外 ⟹ 首次 malloc 写未映射页；
         · 上一版把 512MB 堆预留塞进 .data vsize ⟹ 堆地址落在 .data 中间 ⟹ 堆分配覆盖静态表
           ⟹ 函数指针被踩成数据地址（gdb: RIP=0x201d4d1，该处全 0；RSP=0x4507e880 也在 .data 内）。
       正解：.data 只到静态区末尾；堆留在 .data 之后，由 SizeOfImage 单独覆盖。 */
    int data_vsize = msvcrt_end + out_len[OUT_DATA];
    if (data_vsize < 0x1000) data_vsize = 0x1000;
    data_vsize = (data_vsize + 0xfff) & ~0xfff;
    int data_raw = msvcrt_end + g_data_raw_end; /* D-OBJ: 只写真实内容上界（.data 的零尾由加载器清零） */
    /* D-OBJ-HEAP (2026-10-20 虾米): 自身宿主对象的 **运行时堆** 基址 = 静态区末尾（自切栈顶），堆 向上 增长。
       原先 只把 512MiB 预留 写进 SizeOfImage ⟹ **只保留地址空间、不提交页面** ⟹
       首次 内存分配 写未提交页 → 0xC0000005
       （gdb 实测: 写点 = &__qcc_heap_counter + 302）。
       修: 把 预留 计入 .data 的 **VirtualSize**（raw 不变 ⟹ 文件大小不变），加载器 按节提交。
       仅 对 带 __qcc_heap_counter 的 自身宿主对象 生效（普通小程序 不 背 512MiB）。 */
    if (g_self_heap) data_vsize += 0x20000000;
    if (data_raw < msvcrt_end) data_raw = msvcrt_end;
    data_raw = (data_raw + 511) & ~511;
    if (data_raw < 0x200) data_raw = 0x200; /* 文件对齐 512 */
    int image_size = data_rva + data_vsize + 0x1000;
    /* D-OBJ-LINK: SizeOfImage 必须覆盖**运行时堆**（堆在 .data 之后、且不在任何节的 raw 里）。
       堆预留与编译器自身 `上利()` 同口径 512MB；否则首次 malloc 落未映射页 → 0xC0000005。 */
    {
        long heap_rva = (long)bss_rva_base + out_len[OUT_BSS] + 2560; /* 与 heap_va 同式（去掉 image base） */
        long need_img = heap_rva + 0x20000000;
        if (need_img > image_size) image_size = (int)need_img;
    }
    image_size = (image_size + 0xfff) & ~0xfff;

    fputc('M', f); fputc('Z', f); pad(f, 58); w4(f, 64);
    fputc('P', f); fputc('E', f); fputc(0, f); fputc(0, f);
    w2(f, 0x8664); w2(f, 2); w4(f, 0); w4(f, 0); w4(f, 0);
    w2(f, 0xF0); w2(f, 0x22E);
    w2(f, 0x020B); fputc(0, f); fputc(0, f);
    w4(f, text_size); w4(f, 8); w4(f, 0);
    w4(f, entry_rva); w4(f, text_rva); w8(f, 0x400000);
    w4(f, 0x1000); w4(f, 0x200);
    w2(f, 6); w2(f, 0); w2(f, 0); w2(f, 0); w2(f, 6); w2(f, 0);
    w4(f, 0); w4(f, image_size); w4(f, 0x200); w4(f, 0);
    w2(f, 3); w2(f, 0x8100);
    w8(f, 0x4000000); w8(f, 0x400000); w8(f, 0x100000); w8(f, 0x1000);
    w4(f, 0); w4(f, 16);
    w4(f, 0); w4(f, 0);
    w4(f, data_rva_base + kdesc_off); w4(f, msvcrt_n > 0 ? 60 : 40);
    w4(f, 0); w4(f, 0); /* di=2 TLS */
    w4(f, g_pdata_rva); w4(f, g_pdata_len); /* di=3 Exception Directory (.pdata, fix 2026-08-07) */
    for (int di = 4; di < 16; di++) { w4(f, 0); w4(f, 0); }

    fputs(".text", f); pad(f, 3);
    w4(f, text_size); w4(f, text_rva); w4(f, text_size); w4(f, text_foff);
    w4(f, 0); w4(f, 0); w2(f, 0); w2(f, 0); w4(f, 0x60000020);

    int data_foff = text_foff + text_size;
    fputs(".data", f); pad(f, 3);
    w4(f, data_vsize); w4(f, data_rva); w4(f, data_raw); w4(f, data_foff);
    w4(f, 0); w4(f, 0); w2(f, 0); w2(f, 0); w4(f, 0xC0000040);

    int pos = (int)ftell(f);
    while (pos < text_foff) { fputc(0, f); pos++; }
    /* .text 节: 代码 + 只读数据（.rdata 系），节偏移与布局一致（fix 2026-08-07: 复用 g_sec_start，含节对齐） */
    {
        int cur = 0;
        for (int w = 0; w <= OUT_RDAT; w++) {
            if (getenv("JYLD_DBG_SEC"))
                fprintf(stderr, "[WSEC] w=%d sec_start=%d out_len=%d out_cap=%d cur=%d data=%p ftell=%ld\n",
                        w, g_sec_start[w], out_len[w], out_cap[w], cur, (void*)out_data[w], ftell(f));
            while (cur < g_sec_start[w]) { fputc(0, f); cur++; }
            if (out_len[w]) fwrite(out_data[w], 1, out_len[w], f);
            cur += out_len[w];
        }
    }
    int end = text_foff + text_size;
    pos = (int)ftell(f);
    while (pos < end) { fputc(0, f); pos++; }

    fseek(f, data_foff, SEEK_SET);
    int heap_start = 0x400000 + bss_rva_base + 4 * total_stc_n + 2560;
    w4(f, heap_start); w4(f, 0);
    /* kernel32 IAT @0x08 (resolved_va = data+8+8*sym), ILT 紧随其后 (fix 2026-08-07: 显式 fseek, 与槽数无关) */
    fseek(f, data_foff + 0x08, SEEK_SET);
    for (int s = 0; s < k32_n; s++) w8(f, (long long)(data_rva_base + k32_off[s]));
    w8(f, 0);
    fseek(f, data_foff + k32_ilt, SEEK_SET);
    for (int s = 0; s < k32_n; s++) w8(f, (long long)(data_rva_base + k32_off[s]));
    w8(f, 0);
    /* kernel32 desc (动态位置, fix 2026-08-07) */
    fseek(f, data_foff + kdesc_off, SEEK_SET);
    w4(f, data_rva_base + k32_ilt); w4(f, 0); w4(f, 0); /* OriginalFirstThunk=ILT */
    w4(f, data_rva_base + k32_dll_off); w4(f, data_rva_base + 0x08); /* Name + FirstThunk=IAT */
    for (int di = 0; di < 5; di++) w4(f, 0);
    for (int s = 0; s < k32_n; s++) {
        fseek(f, data_foff + k32_off[s], SEEK_SET);
        w2(f, 0);
        fputs(k32_names[k32_used[s]], f);
        fputc(0, f);
    }
    fseek(f, data_foff + k32_dll_off, SEEK_SET);
    fputs("kernel32.dll", f); fputc(0, f);
    /* ===== msvcrt.dll 导入区（desc@0xAC，hint 紧跟 kernel32, IAT/ILT 动态） ===== */
    if (msvcrt_n > 0) {
        /* 计算 .data 内偏移 (fix 2026-08-07: 起点跟随动态 kernel32 hint 区) */
        int mhint = k32_dll_off + 13;         /* kernel32 hint+名字 结束 */
        for (int s = 0; s < msvcrt_n; s++)
            mhint += 2 + (int)strlen(msvcrt_names[msvcrt_used[s]]) + 1;
        int mdll = mhint;                     /* "msvcrt.dll" */
        int miat = (mdll + 11 + 7) & ~7;                 /* msvcrt IAT (8 对齐, fix 2026-08-07, 与 layout 一致) */
        int milt = miat + msvcrt_n * 8 + 8;       /* msvcrt ILT (+8: IAT 终止 0, fix 2026-08-22 t48) */
        /* msvcrt 导入描述符 (动态位置, fix 2026-08-07) */
        fseek(f, data_foff + mdesc_off, SEEK_SET);
        w4(f, data_rva_base + milt); /* OriginalFirstThunk = ILT RVA */
        w4(f, 0); w4(f, 0);
        w4(f, data_rva_base + mdll); /* Name = "msvcrt.dll" RVA */
        w4(f, data_rva_base + miat); /* FirstThunk = IAT RVA */
        /* C10d: terminator 移到所有附加库 desc 之后 */
        /* msvcrt hint/names (紧跟 kernel32, fix 2026-08-07) */
        int hoff = k32_dll_off + 13;
        for (int s = 0; s < msvcrt_n; s++) {
            fseek(f, data_foff + hoff, SEEK_SET);
            w2(f, 0);
            fputs(msvcrt_names[msvcrt_used[s]], f);
            fputc(0, f);
            hoff += 2 + (int)strlen(msvcrt_names[msvcrt_used[s]]) + 1;
        }
        /* "msvcrt.dll" */
        fseek(f, data_foff + mdll, SEEK_SET);
        fputs("msvcrt.dll", f); fputc(0, f);
        /* msvcrt IAT + ILT（loader 填真实地址） */
        hoff = k32_dll_off + 13;
        for (int s = 0; s < msvcrt_n; s++) {
            fseek(f, data_foff + miat + s * 8, SEEK_SET);
            w8(f, (long long)(data_rva_base + hoff));
            hoff += 2 + (int)strlen(msvcrt_names[msvcrt_used[s]]) + 1;
        }
        fseek(f, data_foff + miat + msvcrt_n * 8, SEEK_SET);
        w8(f, 0); /* IAT 终止 0 (fix 2026-08-22 t48: 原缺终止 → loader 读越界到 out_data → STATUS_ENTRYPOINT_NOT_FOUND) */
        hoff = k32_dll_off + 13;
        for (int s = 0; s < msvcrt_n; s++) {
            fseek(f, data_foff + milt + s * 8, SEEK_SET);
            w8(f, (long long)(data_rva_base + hoff));
            hoff += 2 + (int)strlen(msvcrt_names[msvcrt_used[s]]) + 1;
        }
        fseek(f, data_foff + milt + msvcrt_n * 8, SEEK_SET);
        w8(f, 0); /* ILT 终止 0 (fix 2026-08-22 t48) */
    }
    /* ===== C10d: 附加库 desc/hint/dll/IAT/ILT ===== */
    for (int li = 0; li < extra_n; li++) {
        ExtraLib *e = &extras[li];
        fseek(f, data_foff + e->desc_off, SEEK_SET);
        w4(f, data_rva_base + e->ilt_off);
        w4(f, 0); w4(f, 0);
        w4(f, data_rva_base + e->dll_off);
        w4(f, data_rva_base + e->iat_off);
        if (li == extra_n - 1) { for (int z = 0; z < 5; z++) w4(f, 0); }
        int ho = e->hint_off;
        for (int s = 0; s < e->n; s++) {
            fseek(f, data_foff + ho, SEEK_SET);
            w2(f, 0);
            fputs(e->names[e->used[s]], f);
            fputc(0, f);
            ho += 2 + (int)strlen(e->names[e->used[s]]) + 1;
        }
        fseek(f, data_foff + e->dll_off, SEEK_SET);
        fputs(e->dll, f); fputc(0, f);
        ho = e->hint_off;
        for (int s = 0; s < e->n; s++) {
            fseek(f, data_foff + e->iat_off + s * 8, SEEK_SET);
            w8(f, (long long)(data_rva_base + ho));
            fseek(f, data_foff + e->ilt_off + s * 8, SEEK_SET);
            w8(f, (long long)(data_rva_base + ho));
            ho += 2 + (int)strlen(e->names[e->used[s]]) + 1;
        }
        fseek(f, data_foff + e->iat_off + e->n * 8, SEEK_SET); w8(f, 0);
        fseek(f, data_foff + e->ilt_off + e->n * 8, SEEK_SET); w8(f, 0);
    }
    /* 可写 .data 初始化内容（导入区之后） */
    if (out_len[OUT_DATA]) {
        if (getenv("JYLD_DEBUG")) {
            fprintf(stderr, "[PEW] out_data[4]+0xa5288 = 0x%x (before fwrite)\n", *(unsigned int*)(out_data[OUT_DATA] + 0xa5288));
            fprintf(stderr, "[PEW] out_data[4]+0xa5188 = 0x%x\n", *(unsigned int*)(out_data[OUT_DATA] + 0xa5188));
            fprintf(stderr, "[PEW] out_data[4]+0xa5270.. = ");
            for (int k = 0; k < 8; k++) fprintf(stderr, "%08x ", *(unsigned int*)(out_data[OUT_DATA] + 0xa5270 + k*4));
            fprintf(stderr, "\n");
        }
        fseek(f, data_foff + msvcrt_end, SEEK_SET);
        int dw = data_raw - msvcrt_end; /* D-OBJ: raw 之外的零尾 不写盘 */
        if (dw > out_len[OUT_DATA]) dw = out_len[OUT_DATA];
        if (dw < 0) dw = 0;
        if (dw) fwrite(out_data[OUT_DATA], 1, dw, f);
        if (getenv("JYLD_DEBUG")) {
            fprintf(stderr, "[PEW] msvcrt_end=%d out_len=%d data_foff=0x%x fwrite_pos=0x%x data_raw=0x%x\n", msvcrt_end, out_len[OUT_DATA], data_foff, data_foff + msvcrt_end, data_raw);
            fflush(f);
            unsigned int v; fseek(f, data_foff + msvcrt_end + 0xa5288, SEEK_SET); fread(&v, 1, 4, f);
            fprintf(stderr, "[PEW] after-fwrite file@vtable = 0x%x\n", v);
        }
    }
    /* pad .data to raw size（从 .data 内容之后开始，勿覆盖） */
    {
        int dw2 = data_raw - msvcrt_end;
        if (dw2 > out_len[OUT_DATA]) dw2 = out_len[OUT_DATA];
        if (dw2 < 0) dw2 = 0;
        fseek(f, data_foff + msvcrt_end + dw2, SEEK_SET);
    }
    pos = (int)ftell(f);
    int data_end = data_foff + data_raw;
    while (pos < data_end) { fputc(0, f); pos++; }
}

/* ---------- `--ar`：GNU ar 写器（台账 D56 · 2026-10-25） ----------
 * 为什么放在 jyld 里：链接器已经拥有 **COFF 符号表 / 节表 / GNU ar 读取** 的全部知识
 * （`parse_coff` / `parse_archive`）⟹ 写库只需复用同一份解析；另立第三方二进制会重复。
 * 产出格式与 GNU ar 一致：`!<arch>\n` + 符号索引成员 `/` + 长名表 `//`（按需）+ 每成员 60 字节头。
 * 索引成员内容 = [BE32 符号数][BE32 成员头偏移 ×n][NUL 结尾名字 ×n]（GNU 约定，顺序一致）。
 */
static void wr_be32(FILE *f, unsigned v) {
    fputc((int)((v >> 24) & 0xFF), f); fputc((int)((v >> 16) & 0xFF), f);
    fputc((int)((v >> 8) & 0xFF), f); fputc((int)(v & 0xFF), f);
}
static void ar_hdr(FILE *f, const char *name16, int size) {
    char nm[16]; memset(nm, ' ', 16);
    int n = (int)strlen(name16); if (n > 16) n = 16;
    memcpy(nm, name16, n);
    fwrite(nm, 1, 16, f);
    char buf[16];
    sprintf(buf, "%-12d", 0); fwrite(buf, 1, 12, f);          /* date */
    sprintf(buf, "%-6d", 0);  fwrite(buf, 1, 6, f);           /* uid */
    sprintf(buf, "%-6d", 0);  fwrite(buf, 1, 6, f);           /* gid */
    sprintf(buf, "%-8d", 0);  fwrite(buf, 1, 8, f);           /* mode */
    sprintf(buf, "%-10d", size); fwrite(buf, 1, 10, f);       /* size */
    fwrite("`\n", 1, 2, f);
}

#define AR_MAXSYM 4096
typedef struct { char name[NSYMLEN]; int mem; } ArSym;

static int ar_write(const char *out, char **ins, int n) {
    if (n <= 0) { fprintf(stderr, "jyld --ar: 需要至少一个成员对象\n"); return 1; }
    uint8_t *body[1024]; int body_len[1024]; const char *nm[1024];
    static ArSym syms[AR_MAXSYM]; int nsym = 0;
    long long longnames_len = 0; int need_long = 0;
    for (int i = 0; i < n; i++) {
        int len = 0;
        uint8_t *b = read_all(ins[i], &len);
        if (!b) { fprintf(stderr, "jyld --ar: cannot open %s\n", ins[i]); return 1; }
        if (len < 20 + 40 || r2(b) != 0x8664) {           /* IMAGE_FILE_MACHINE_AMD64 */
            fprintf(stderr, "jyld --ar: %s 不是 x86-64 COFF 对象（machine=%04X）\n", ins[i], len >= 2 ? r2(b) : 0);
            return 1;
        }
        body[i] = b; body_len[i] = len;
        const char *base = ins[i];
        for (const char *p = ins[i]; *p; p++) if (*p == '/' || *p == '\\') base = p + 1;
        nm[i] = base;
        if ((int)strlen(base) + 1 > 15) { need_long = 1; longnames_len += (long long)strlen(base) + 2; }
        int symptr = r4(b + 8), nsym_o = r4(b + 12);
        int strtab = symptr + 18 * nsym_o;                 /* COFF 字符串表紧随符号表 */
        for (int s = 0; s < nsym_o && nsym < AR_MAXSYM; s += 1) {
            const uint8_t *e = b + symptr + 18 * s;
            char sname[NSYMLEN]; sname[0] = 0;
            if (e[0] == 0 && e[1] == 0 && e[2] == 0 && e[3] == 0) {
                unsigned off = (unsigned)r4(e + 4);
                const char *src = (const char *)(b + strtab + off);
                int k = 0; while (k < NSYMLEN - 1 && src[k]) { sname[k] = src[k]; k++; }
                sname[k] = 0;
            } else {
                int k = 0; while (k < 8 && e[k]) { sname[k] = (char)e[k]; k++; }
                sname[k] = 0;
            }
            int secnum = (short)r2(e + 12);
            int cls = e[16];
            if (!sname[0] || secnum <= 0) { s += e[17]; continue; }          /* 未定义/绝对 不进索引 */
            if (cls != 2 && cls != 105) { s += e[17]; continue; }            /* EXTERNAL / WEAK_EXTERNAL */
            int dup = 0;
            for (int q = 0; q < nsym; q++) if (!strcmp(syms[q].name, sname)) { dup = 1; break; }
            if (!dup) { memcpy(syms[nsym].name, sname, NSYMLEN); syms[nsym].name[NSYMLEN - 1] = 0; syms[nsym].mem = i; nsym++; }
            s += e[17];
        }
    }
    int symdata = 4 + 4 * nsym;
    for (int q = 0; q < nsym; q++) symdata += (int)strlen(syms[q].name) + 1;
    long long base = 8 + 60 + symdata + (symdata & 1);
    if (need_long) base += 60 + longnames_len + (long long)(longnames_len & 1);
    long long moff[1024];
    { long long acc = base;
      for (int i = 0; i < n; i++) { moff[i] = acc; acc += 60 + body_len[i] + (body_len[i] & 1); } }

    FILE *f = fopen(out, "wb");
    if (!f) { fprintf(stderr, "jyld --ar: 无法创建 %s\n", out); return 1; }
    fwrite("!<arch>\n", 1, 8, f);
    ar_hdr(f, "/", symdata);
    wr_be32(f, (unsigned)nsym);
    for (int q = 0; q < nsym; q++) wr_be32(f, (unsigned)moff[syms[q].mem]);
    for (int q = 0; q < nsym; q++) fwrite(syms[q].name, 1, strlen(syms[q].name) + 1, f);
    if (symdata & 1) fputc('\n', f);
    long long lofs = 0; int lofs_of[1024];
    if (need_long) {
        ar_hdr(f, "//", (int)longnames_len);
        for (int i = 0; i < n; i++) {
            if ((int)strlen(nm[i]) + 1 > 15) {
                lofs_of[i] = (int)lofs;
                fwrite(nm[i], 1, strlen(nm[i]), f); fwrite("/\n", 1, 2, f);
                lofs += (long long)strlen(nm[i]) + 2;
            } else lofs_of[i] = -1;
        }
        if (longnames_len & 1) fputc('\n', f);
    }
    for (int i = 0; i < n; i++) {
        char hname[32];
        if (lofs_of[i] >= 0) sprintf(hname, "/%d", lofs_of[i]);
        else sprintf(hname, "%s/", nm[i]);
        ar_hdr(f, hname, body_len[i]);
        fwrite(body[i], 1, body_len[i], f);
        if (body_len[i] & 1) fputc('\n', f);
    }
    fclose(f);
    fprintf(stderr, "jyld --ar: %s 已写出（%d 成员 / %d 符号）\n", out, n, nsym);
    return 0;
}

/* ---------- 主入口 ---------- */
int main(int argc, char **argv) {
    const char *outf = "a.exe";
    const char *inputs[MAX_OBJS];
    int input_n = 0;
    int argi = 1;
    if (argc > 2 && !strcmp(argv[1], "--ar")) return ar_write(argv[2], &argv[3], argc - 3);
    while (argc > argi) {
        if (!strcmp(argv[argi], "-o") && argc > argi + 1) { outf = argv[argi + 1]; argi += 2; continue; }
        if (!strcmp(argv[argi], "--help")) {
            printf("jyld v1 — 启元 COFF 链接器\nUsage: jyld [-o out.exe] file.o [file.o ...] [lib.a ...]\n");
            return 0;
        }
        if (argv[argi][0] == '-') { fprintf(stderr, "jyld: unknown option %s\n", argv[argi]); return 1; }
        inputs[input_n++] = argv[argi];
        argi++;
    }
    for (int i = 0; i < input_n; i++) {
        int len = 0;
        uint8_t *b = read_all(inputs[i], &len);
        if (!b) { fprintf(stderr, "jyld: cannot open %s\n", inputs[i]); return 1; }
        if (len >= 8 && !memcmp(b, "!<arch>\n", 8)) {
            if (parse_archive(inputs[i], b, len) != 0) return 1;
        } else {
            if (parse_coff(inputs[i], b, len) != 0) return 1;
        }
    }
    if (resolve_all() != 0) return 1;
    crt_reserve = crt_stub_len();
    layout();
    apply_relocs();
    /* D6 调试仪器 (2026-11-03 虾米): JYLD_MAP=<path> ⟹ 导出 每 对象 .text 基址 + 全部 符号 绝对 VA.
       用途: 崩溃地址 (gdb rip / 调用栈) → 函数名 的 秒级 映射; 只 在 环境变量 设置 时 生效 ⟹ 正常 链接 零 影响. */
    if (getenv("JYLD_MAP")) {
        FILE *mf = fopen(getenv("JYLD_MAP"), "w");
        if (mf) {
            for (int mo = 0; mo < obj_n; mo++) {
                JObj *o = &objs[mo];
                long long tbase = -1;
                for (int ms = 0; ms < o->nsec; ms++)
                    if (o->sec_map[ms] == OUT_TEXT && tbase < 0)
                        tbase = 0x400000LL + o->secs[ms].rva;
                if (tbase >= 0) fprintf(mf, "OBJ\t%s\t%llx\n", o->filename, tbase);
                for (int sy = 0; sy < o->nsym; sy++) {
                    JSym *s = &o->syms[sy];
                    if (s->sec > 0 && s->sec <= o->nsec && s->name[0])
                        fprintf(mf, "SYM\t%s\t%llx\n", s->name, s->resolved_va);
                }
            }
            fclose(mf);
        }
    }
    /* 布局后取 main 的最终地址（resolved_va 此时已定） */
    long long main_va = -1;
    for (int i = 0; i < gsym_n; i++) {
        if (!strcmp(gsyms[i].name, "main") || !strcmp(gsyms[i].name, "主")) {
            if (gsyms[i].defined && gsyms[i].obj >= 0) {
                main_va = objs[gsyms[i].obj].syms[gsyms[i].sym].resolved_va;
                break;
            }
        }
    }
    if (main_va < 0) { fprintf(stderr, "jyld: no main() defined\n"); return 1; }
    /* 生成真 CRT（main_va/data_rva_base/stc_n 已定），写入预留位置 */
    int crt_off = out_len[OUT_TEXT] - crt_reserve - msvcrt_direct_n * 6 - k32_thunk_n * 6 - extra_direct_total * 6; /* C10d */
    if (getenv("JYLD_DBG_SEC"))
        fprintf(stderr, "[CRT] out_len_text=%d crt_reserve=%d msvcrt_direct_n=%d k32_thunk_n=%d extra_direct_total=%d crt_off=%d crt_end=%d\n",
                out_len[OUT_TEXT], crt_reserve, msvcrt_direct_n, k32_thunk_n, extra_direct_total, crt_off, crt_off + crt_reserve);
    uint8_t *stub = (uint8_t*)malloc(4096);
    int stub_len = gen_crt(stub, crt_off, (int)main_va);
    if (stub_len != crt_reserve) {
        fprintf(stderr, "jyld: internal: crt len mismatch %d vs %d\n", stub_len, crt_reserve);
        return 1;
    }
    memcpy(out_data[OUT_TEXT] + crt_off, stub, stub_len);
    free(stub);
    /* 生成 msvcrt thunk：每个直接调用的 libc 函数一个 `jmp qword [rip+IAT槽]` */
    {
        int thunk_start = crt_off + crt_reserve; /* thunk 在 CRT 之后 */
        for (int d = 0; d < msvcrt_direct_n; d++) {
            int slot = msvcrt_direct_slot[d];
            int off = thunk_start + d * 6;
            uint8_t *at = out_data[OUT_TEXT] + off;
            at[0] = 0xFF; at[1] = 0x25; /* jmp qword [rip+disp32] */
            int iat_va = 0x400000 + data_rva_base + msvcrt_iat_off + 8 * slot;
            int disp = iat_va - (0x400000 + 0x1000 + off + 6);
            w4_at(at + 2, disp);
        }
        /* kernel32 thunk (fix 2026-08-07): 在 msvcrt thunk 之后 */
        int kthunk_start = thunk_start + msvcrt_direct_n * 6;
        for (int t = 0; t < k32_thunk_n; t++) {
            int slot = k32_thunk_slot[t];
            int off = kthunk_start + t * 6;
            uint8_t *at = out_data[OUT_TEXT] + off;
            at[0] = 0xFF; at[1] = 0x25; /* jmp qword [rip+disp32] */
            int iat_va = 0x400000 + data_rva_base + 8 + 8 * slot;
            int disp = iat_va - (0x400000 + 0x1000 + off + 6);
            w4_at(at + 2, disp);
        }
        /* C10d: 附加库 thunk */
        int ethunk_start = kthunk_start + k32_thunk_n * 6;
        int eacc = 0;
        for (int li = 0; li < extra_n; li++) {
            ExtraLib *e = &extras[li];
            for (int d = 0; d < e->direct_n; d++) {
                int slot = e->direct_slot[d];
                int off = ethunk_start + (eacc + d) * 6;
                uint8_t *at = out_data[OUT_TEXT] + off;
                at[0] = 0xFF; at[1] = 0x25;
                int iat_va = 0x400000 + data_rva_base + e->iat_off + 8 * slot;
                w4_at(at + 2, iat_va - (0x400000 + 0x1000 + off + 6));
            }
            eacc += e->direct_n;
        }
    }
    int entry_rva = 0x1000 + crt_off;

    FILE *f = fopen(outf, "wb");
    if (!f) { fprintf(stderr, "jyld: cannot write %s\n", outf); return 1; }
    write_pe(f, entry_rva);
    fclose(f);
    printf("jyld: %s linked (%d objs, text=%d bytes, entry=0x%X)\n", outf, obj_n,
           out_len[OUT_TEXT] + out_len[OUT_STR] + out_len[OUT_DBL], entry_rva);
    if (getenv("JYLD_SYMS")) {
        FILE *sf = fopen("_syms.txt", "w");
        for (int g = 0; g < gsym_n; g++) {
            if (1) {
                long long va = 0;
                if (gsyms[g].defined && gsyms[g].obj >= 0 && gsyms[g].sym >= 0)
                    va = objs[gsyms[g].obj].syms[gsyms[g].sym].resolved_va;
                if (sf) fprintf(sf, "[SYM] %-44s va=0x%llx obj=%d\n", gsyms[g].name, va, gsyms[g].obj);
            }
        }
        if (sf) fclose(sf);
    }
    return 0;
}
