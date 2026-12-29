#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""check_sysdecl_nested_union.py —— 系统声明面补全 + typedef 嵌套匿名联合体 判据（R21 SYSDECL）

背景（2026-12-23 虾米 · R21 根治；redis 21 余留 BOTH-FAIL 清零到平台边界）：
  ① 系统声明/宏缺口（甲言跳过 `<...>` 系统头 ⟹ 声明/宏 不可见 ⟹ A1001）：
     - 函数 白名单（后聚）缺 POSIX/ISO C 名：kill/flock/glob/lstat/execve/ftello/llroundl/ceill/
       pthread_attr_getstacksize/waitpid/globfree/pthread_cancel/writev/sysconf/fchmod/localtime_r/
       ctime_r/setitimer/pthread_setcancelstate 等；
     - 常量 宏（命宏加）缺 IOV_MAX / MAXPATHLEN / LOCK_* / MAP_ANON* / LOG_* / S_I*USR / WNOHANG /
       RTLD_* / RLIMIT_* / SI_USER / _SC_PAGESIZE 等；
     - `<signal.h>` 内建 struct sigaction 缺 POSIX `sa_sigaction` 成员；缺 POSIX 信号号（SIGALRM/SIGKILL/…）与 SA_* 标志；
     - `<time.h>` 内建缺 localtime_r/gmtime_r/ctime_r/asctime_r 原型；缺 `<sys/wait.h>` 内建（W* 参数宏）；
  ② typedef 匿名 struct/union 内 **嵌套具名 union/struct 带体**（`union { union I { … } u; } y;`）：
     typedef 解析路径的匿名体字段分支 把「标签分支」与「左花分支」写成 else-if ⟹ 有标签时体不被解析；
     且其内联体字段循环 是可递归的割据副本 ⟹ 改走 体注册 单点（C11 6.7.2.1 任意层嵌套）。
     实测 redis t_zset.c `typedef struct { … union { union _iterset { struct { int *is; int ii; } is; … } set; } iter; } zsetopsrc;`
     ⟹ `sizeof(zsetopsrc)` A1001；修后 与 gcc 同 layout。
判据（全部通过才 PASS）：
  S1 静态防回退：主源含 R21 各修标注片段
  B1 运行态：缩水 zsetopsrc 布局/字段访问 + sigaction.sa_sigaction + W* 参数宏 + 各 POSIX 常量值 == gcc 期望（legacy/IR 两路）
  B2 编译态：引用 新白名单 POSIX 函数（-c 编译两路 rc=0；Windows 无这些符号不链接）
  F1 `check_ir_owns_codegen.py` 16 条全绿 · F2 `check_ir_forms.py` 25/25

用法：python scripts\\check_sysdecl_nested_union.py [--cc qcc_zh_v2.exe]
退出码：0 = PASS；1 = FAIL；2 = 环境未就绪
"""
from qcc_codegen import ENV_VAR as _QCGEN
import argparse
import hashlib
import os
import subprocess
import sys
import tempfile

sys.stdout.reconfigure(encoding='utf-8', errors='replace')

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAIN = os.path.join(ROOT, 'srclib_jiayan', 'qcc_zh.jy')

B1 = r'''#include <stdio.h>
#include <signal.h>
#include <sys/wait.h>
typedef struct {
    int type;
    union {
        union _iterset {
            struct { int *is; int ii; } is;
            struct { int *d; int di; } ht;
        } set;
    } iter;
} zsetopsrc;
typedef struct { union { union I { int x; } u; } y; } Z2;
int main(void) {
    zsetopsrc z;
    Z2 q;
    struct sigaction act;
    z.iter.set.is.is = 0;
    z.iter.set.is.ii = 7;
    q.y.u.x = 3;
    act.sa_sigaction = 0;
    printf("%d %d %d %d\n", (int)(sizeof(z) > 0), z.iter.set.is.ii, q.y.u.x, (int)(sizeof(act) > 0));
    printf("%d %d %d %d\n", WIFEXITED(256), WEXITSTATUS(256), WIFSIGNALED(256), WTERMSIG(256));
    printf("%d %d %d %d %d %d\n", IOV_MAX, MAXPATHLEN, SA_ONSTACK, LOG_USER, RLIMIT_NOFILE, S_IXUSR);
    printf("%d %d %d %d\n", SIGALRM, SIGKILL, LOCK_EX, WNOHANG);
    return 0;
}
'''

EXPECT = '1 7 3 1\n1 1 0 0\n1024 4096 134217728 8 7 64\n14 9 2 1'

B2 = r'''#include <signal.h>
#include <sys/wait.h>
#include <time.h>
static long dummy(void) {
    long r = 0;
    r += (long)kill(0, 0);
    r += (long)flock(0, 0);
    r += (long)glob(0, 0, 0);
    r += (long)globfree(0);
    r += (long)lstat("x", 0);
    r += (long)execve("x", 0, 0);
    r += (long)ftello(0);
    r += (long)llroundl(1.0);
    r += (long)ceill(1.0);
    r += (long)pthread_attr_getstacksize(0, 0);
    r += (long)pthread_cancel(0);
    r += (long)pthread_setcancelstate(0, 0);
    r += (long)waitpid(0, 0, 0);
    r += (long)writev(0, 0, 0);
    r += (long)sysconf(30);
    r += (long)fchmod(0, 0);
    r += (long)setitimer(0, 0, 0);
    r += (long)localtime_r(0, 0);
    r += (long)ctime_r(0, 0);
    return r;
}
int main(void) { return dummy() == 12345 ? 1 : 0; }
'''

# B3：R21 CTOR26PFIELD —— 指针字段（typedef 结构体双指针成员 `robj **argv`）作下标基，
# legacy 地址口径仍对指针字段发 缓劣 载指针值；IR 态26 免解须用 免解取址 快照区分取址/下标基。
B3 = r'''struct RedisObject { int refcount; void *ptr; };
typedef struct RedisObject robj;
struct LoadEntry { char *path; int argc; robj **argv; };
struct RedisModule { char *handle; char *name; int ver; int apiver; void *types; void *usedby; void *using; void *filters; void *a; void *b; void *c; void *d; void *e; struct LoadEntry *loadmod; int blocked_clients; };
struct Ctx { void *getapifuncptr; struct RedisModule *module; };
void *zm(unsigned long n);
void *sdsnew(const char *p);
void f(const char *path, void **module_argv, int module_argc) {
    struct Ctx ctx;
    ctx.module = (struct RedisModule *)zm(8);
    ctx.module->blocked_clients = 0;
    ctx.module->handle = zm(8);
    ctx.module->loadmod = (struct LoadEntry *)zm(8);
    ctx.module->loadmod->path = (char *)sdsnew(path);
    ctx.module->loadmod->argv = module_argc ? (robj **)zm(8) : 0;
    ctx.module->loadmod->argc = module_argc;
    for (int i = 0; i < module_argc; i++) {
        ctx.module->loadmod->argv[i] = module_argv[i];
    }
}
int main(void) { return 0; }
'''


def run_cc(exe, args, env_extra=None):
    env = dict(os.environ)
    env[_QCGEN] = 'legacy'
    if env_extra:
        env.update(env_extra)
    rt = os.path.join(ROOT, 'srclib', 'qcc_rt.c')
    if os.path.exists(rt):
        env['QCC_RT_PATH'] = rt
    p = subprocess.run([exe] + args, capture_output=True, text=True,
                       encoding='utf-8', errors='replace', env=env)
    return p.returncode, (p.stdout or '') + (p.stderr or '')


def norm(txt):
    return '\n'.join(l.rstrip() for l in txt.replace('\r\n', '\n').strip().splitlines())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(ROOT, 'qcc_zh_v2.exe'))
    a = ap.parse_args()
    exe = a.cc if os.path.isabs(a.cc) else os.path.join(ROOT, a.cc)
    if not os.path.exists(exe):
        print(f'[环境] 找不到编译器: {exe}')
        return 2
    if not os.path.exists(MAIN):
        print(f'[环境] 找不到主源: {MAIN}')
        return 2

    bad = 0
    print('=' * 74)
    print('  系统声明面补全 + typedef 嵌套匿名联合体 判据（R21 SYSDECL）')
    print(f'  编译器: {exe}')
    print('=' * 74)

    src = open(MAIN, encoding='utf-8').read()
    ok_s = ('"kill","flock","glob","lstat","execve","ftello","llroundl","ceill","pthread_attr_getstacksize"'
            in src
            and 'void *sa_sigaction;' in src
            and '命宏加("IOV_MAX", "1024"); 命宏加("MAXPATHLEN", "4096");' in src
            and 'R21: POSIX <sys/wait.h> 内建' in src
            and '体注册(符己, 总优)' in src
            and 'R21 CTOR26PFIELD' in src and '免解取址' in src)
    if not ok_s:
        bad += 1
    print('%-4s %-24s %s' % ('PASS' if ok_s else 'FAIL', 'S1_修标注',
                             '白名单/宏/sigaction/sys-wait 内建 + typedef 嵌套体走 体注册' if ok_s
                             else '未找到 R21 标注片段'))

    tmp = tempfile.mkdtemp(prefix='sysdecl_', dir=os.environ.get('TEMP'))
    p1 = os.path.join(tmp, 'B1_sysdecl.c')
    with open(p1, 'w', encoding='utf-8', newline='\n') as f:
        f.write(B1)
    outs = {}
    for mode, env in (('lg', None), ('ir', {_QCGEN: 'ir'})):
        exe_o = os.path.join(tmp, 'b1_%s.exe' % mode)
        rc, out = run_cc(exe, [p1, '-o', exe_o], env)
        if rc != 0:
            bad += 1
            print('FAIL B1 %s 编译失败 rc=%d %s' % (mode, rc, out[:160]))
            break
        erc, eout = run_cc(exe_o, [])
        outs[mode] = (erc, norm(eout))
    if len(outs) == 2:
        ok = (outs['lg'] == outs['ir'] and outs['lg'][0] == 0 and outs['lg'][1] == EXPECT)
        if not ok:
            bad += 1
        print('%-4s %-24s lg_rc=%d out=%r' % ('PASS' if ok else 'FAIL', 'B1_sysdecl_runtime',
              outs['lg'][0], outs['lg'][1][:120]))
        if not ok:
            print('     want=%r' % EXPECT)

    p2 = os.path.join(tmp, 'B2_sysdecl_c.c')
    with open(p2, 'w', encoding='utf-8', newline='\n') as f:
        f.write(B2)
    ok2 = True
    for mode, env in (('lg', None), ('ir', {_QCGEN: 'ir'})):
        o = os.path.join(tmp, 'b2_%s.o' % mode)
        rc, out = run_cc(exe, [p2, '-c', '-o', o], env)
        if rc != 0:
            ok2 = False
            bad += 1
            print('FAIL B2 %s 编译失败 rc=%d %s' % (mode, rc, out[:160]))
            break
    if ok2:
        print('%-4s %-24s lg/ir -c rc=0' % ('PASS', 'B2_sysdecl_compile_only'))

    # B3：指针字段作下标基（R21 CTOR26PFIELD）legacy/IR 逐字节一致
    p3 = os.path.join(tmp, 'B3_ctor26_pfield.c')
    with open(p3, 'w', encoding='utf-8', newline='\n') as f:
        f.write(B3)
    hs = {}
    for mode, env in (('lg', None), ('ir', {_QCGEN: 'ir'})):
        o = os.path.join(tmp, 'b3_%s.o' % mode)
        rc, out = run_cc(exe, [p3, '-c', '-o', o], env)
        hs[mode] = (rc, hashlib.sha256(open(o, 'rb').read()).hexdigest()[:12] if rc == 0 and os.path.exists(o) else 'FAIL')
    ok3 = hs['lg'] == hs['ir'] and hs['lg'][0] == 0
    if not ok3:
        bad += 1
    print('%-4s %-24s LG=%s IR=%s' % ('PASS' if ok3 else 'FAIL', 'B3_ctor26_pfield_index_base',
                                      '%s/%s' % hs['lg'], '%s/%s' % hs['ir']))

    for tag, sname, needle in (('F1_owns', 'check_ir_owns_codegen.py', 'IR 十六条判据全绿'),
                               ('F2_forms', 'check_ir_forms.py', '形态族：25/25 通过')):
        cp = os.path.join(ROOT, 'scripts', sname)
        r = subprocess.run([sys.executable, '-X', 'utf8', cp, '--cc', exe],
                           capture_output=True, text=True, encoding='utf-8', errors='replace')
        out = (r.stdout or '') + (r.stderr or '')
        ok = (r.returncode == 0 and needle in out)
        if not ok:
            bad += 1
        print('%-4s %-24s %s' % ('PASS' if ok else 'FAIL', tag,
                                 needle if ok else ('%s rc=%d' % (sname, r.returncode))))

    print()
    if bad == 0:
        print('[通过 PASS] 系统声明面补全 + typedef 嵌套匿名联合体 判据全绿（S1/B1/B2/F1/F2）')
        return 0
    print(f'[FAIL] 失败 {bad} 项')
    return 1


if __name__ == '__main__':
    sys.exit(main())
