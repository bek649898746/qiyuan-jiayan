# -*- coding: utf-8 -*-
"""T5 probe harness: compile+run each probe with qcc and gcc, compare stdout+rc."""
import os, sys, subprocess, tempfile, shutil

ROOT = r'C:\Users\Administrator\Desktop\qiyuan-jiayan'
CC = sys.argv[1]
OUT = sys.argv[2] if len(sys.argv) > 2 else tempfile.mkdtemp(prefix='t5_')
os.makedirs(OUT, exist_ok=True)

PROBES = {}

PROBES['G01_atomic_var_init'] = r'''
#include <stdatomic.h>
#include <stdio.h>
int main(void){ atomic_int a = ATOMIC_VAR_INIT(0); atomic_store(&a, 7); printf("%d\n", atomic_load(&a)); return 0; }
'''

PROBES['G02_atomic_lowering'] = r'''
#include <stdatomic.h>
#include <stdio.h>
int main(void){ atomic_int a = ATOMIC_VAR_INIT(0); int old = atomic_fetch_add(&a, 5); printf("%d %d\n", old, atomic_load(&a)); return 0; }
'''

PROBES['G03_fetch_ops'] = r'''
#include <stdatomic.h>
#include <stdio.h>
int main(void){
  atomic_int a = ATOMIC_VAR_INIT(10);
  int r1 = atomic_fetch_sub(&a, 3);
  int r2 = atomic_fetch_and(&a, 6);
  int r3 = atomic_fetch_or(&a, 9);
  int r4 = atomic_fetch_xor(&a, 3);
  int r5 = atomic_exchange(&a, 20);
  printf("%d %d %d %d %d %d\n", r1, r2, r3, r4, r5, atomic_load(&a));
  return 0;
}
'''

PROBES['G04_cas'] = r'''
#include <stdatomic.h>
#include <stdio.h>
int main(void){
  atomic_int a = ATOMIC_VAR_INIT(5);
  int e = 5;
  int ok1 = atomic_compare_exchange_strong(&a, &e, 9);
  int e2 = 5;
  int ok2 = atomic_compare_exchange_strong(&a, &e2, 11);
  int e3 = 9;
  int ok3 = atomic_compare_exchange_weak(&a, &e3, 12);
  printf("%d %d %d %d %d %d\n", ok1, ok2, e2, ok3, e3, atomic_load(&a));
  return 0;
}
'''

PROBES['G05_atomic_flag'] = r'''
#include <stdatomic.h>
#include <stdio.h>
int main(void){
  atomic_flag f = ATOMIC_FLAG_INIT;
  int a = atomic_flag_test_and_set(&f);
  int b = atomic_flag_test_and_set(&f);
  atomic_flag_clear(&f);
  int c = atomic_flag_test_and_set(&f);
  printf("%d %d %d\n", a, b, c);
  return 0;
}
'''

PROBES['G06_fence'] = r'''
#include <stdatomic.h>
#include <stdio.h>
int main(void){
  atomic_thread_fence(memory_order_seq_cst);
  atomic_thread_fence(memory_order_acquire);
  atomic_signal_fence(memory_order_seq_cst);
  printf("fence ok\n");
  return 0;
}
'''

PROBES['G07_pthread'] = r'''
#include <pthread.h>
#include <stdatomic.h>
#include <stdio.h>
static atomic_int counter = ATOMIC_VAR_INIT(0);
static void *worker(void *arg){ int id = (int)(long long)arg; for (int i=0;i<1000;i++) atomic_fetch_add(&counter, 1); return (void *)(long long)(id + 1); }
int main(void){
  pthread_t t1, t2;
  if (pthread_create(&t1, 0, worker, (void*)1)) return 2;
  if (pthread_create(&t2, 0, worker, (void*)2)) return 3;
  void *r1=0,*r2=0;
  pthread_join(t1, &r1);
  pthread_join(t2, &r2);
  printf("%d %lld %lld\n", atomic_load(&counter), (long long)r1, (long long)r2);
  return 0;
}
'''

PROBES['G07_pthread_mutex'] = r'''
#include <pthread.h>
#include <stdio.h>
static int shared = 0;
static pthread_mutex_t m;
static void *worker(void *arg){ (void)arg; for (int i=0;i<1000;i++){ pthread_mutex_lock(&m); shared++; pthread_mutex_unlock(&m); } return 0; }
int main(void){
  pthread_t t1, t2;
  pthread_mutex_init(&m, 0);
  pthread_create(&t1, 0, worker, 0);
  pthread_create(&t2, 0, worker, 0);
  pthread_join(t1, 0); pthread_join(t2, 0);
  printf("%d\n", shared);
  pthread_mutex_destroy(&m);
  return 0;
}
'''

PROBES['G08_threads_h'] = r'''
#include <threads.h>
#include <stdio.h>
static int work(void *arg){ return (int)(long long)arg + 10; }
int main(void){
  thrd_t t; int r = 0;
  if (thrd_create(&t, work, (void*)5) != thrd_success) return 2;
  thrd_join(t, &r);
  printf("%d\n", r);
  return 0;
}
'''

PROBES['G09_gcc_atomic_builtins'] = r'''
#include <stdio.h>
int main(void){
  int x = 0;
  int a = __atomic_fetch_add(&x, 5, __ATOMIC_SEQ_CST);
  int b = __sync_add_and_fetch(&x, 2);
  printf("%d %d %d\n", a, b, x);
  return 0;
}
'''

PROBES['G10_lock_free'] = r'''
#include <stdatomic.h>
#include <stdio.h>
int main(void){
  atomic_int a = ATOMIC_VAR_INIT(0);
  atomic_store_explicit(&a, 4, memory_order_relaxed);
  int v = atomic_load_explicit(&a, memory_order_relaxed);
  printf("%d %d\n", atomic_is_lock_free(&a), v);
  return 0;
}
'''

PROBES['G11_thread_local'] = r'''
#include <stdio.h>
#include <pthread.h>
static _Thread_local int tv = 1;
static void *w1(void *a){ (void)a; tv = 111; printf("w1=%d\n", tv); return 0; }
static void *w2(void *a){ (void)a; tv = 222; printf("w2=%d\n", tv); return 0; }
int main(void){
  pthread_t a,b;
  pthread_create(&a,0,w1,0); pthread_join(a,0);
  pthread_create(&b,0,w2,0); pthread_join(b,0);
  printf("done\n");
  return 0;
}
'''

PROBES['G12_atomic_llong64'] = r'''
#include <stdatomic.h>
#include <stdio.h>
int main(void){
  atomic_llong a = ATOMIC_VAR_INIT(5000000000LL);
  long long v = atomic_load(&a);
  atomic_store(&a, 6000000000LL);
  long long s = atomic_load(&a);
  long long o1 = atomic_fetch_add(&a, 7);
  long long o2 = atomic_fetch_sub(&a, 3);
  long long o3 = atomic_fetch_and(&a, 0x0FFFFFFFFLL);
  long long o4 = atomic_fetch_or(&a, 0x100000000LL);
  long long o5 = atomic_fetch_xor(&a, 0x000000002LL);
  long long o6 = atomic_exchange(&a, 8000000000LL);
  long long now = atomic_load(&a);
  printf("%lld %lld %lld %lld %lld %lld %lld %lld %lld\n", v, s, o1, o2, o3, o4, o5, o6, now);
  return 0;
}
'''

PROBES['G13_atomic_llong64_cas'] = r'''
#include <stdatomic.h>
#include <stdio.h>
int main(void){
  atomic_llong a = ATOMIC_VAR_INIT(5000000000LL);
  long long e1 = 5000000000LL;
  int ok1 = atomic_compare_exchange_strong(&a, &e1, 9000000000LL);
  long long e2 = 5000000000LL;
  int ok2 = atomic_compare_exchange_strong(&a, &e2, 10000000000LL);
  long long e3 = 9000000000LL;
  int ok3 = atomic_compare_exchange_weak(&a, &e3, 11000000000LL);
  long long now = atomic_load(&a);
  printf("%d %d %lld %d %lld %lld\n", ok1, ok2, e2, ok3, e3, now);
  return 0;
}
'''

PROBES['G14_atomic64_explicit'] = r'''
#include <stdatomic.h>
#include <stdio.h>
int main(void){
  atomic_llong a;
  atomic_init(&a, 4000000000LL);
  atomic_store_explicit(&a, 5000000000LL, memory_order_relaxed);
  long long v = atomic_load_explicit(&a, memory_order_relaxed);
  long long old = atomic_fetch_add_explicit(&a, 1, memory_order_seq_cst);
  long long old2 = atomic_fetch_sub_explicit(&a, 2, memory_order_acq_rel);
  long long ex = atomic_exchange_explicit(&a, 7000000000LL, memory_order_seq_cst);
  printf("%lld %lld %lld %lld %lld\n", v, old, old2, ex, atomic_load(&a));
  return 0;
}
'''

PROBES['G15_atomic_llong_ptr_and_globals'] = r'''
#include <stdatomic.h>
#include <stdio.h>
static atomic_llong g = ATOMIC_VAR_INIT(123456789012LL);
int main(void){
  atomic_store(&g, 5000000000LL);
  long long x = atomic_fetch_add(&g, 1000000000LL);
  long long y = atomic_load(&g);
  long long *p = (long long *)&g;
  printf("%lld %lld %lld\n", x, y, *p);
  return 0;
}
'''

PROBES['G16_atomic_llong64_large_delta'] = r'''
#include <stdatomic.h>
#include <stdio.h>
int main(void){
  atomic_llong a = ATOMIC_VAR_INIT(0);
  long long o1 = atomic_fetch_add(&a, 5000000000LL);
  long long v1 = atomic_load(&a);
  long long o2 = atomic_fetch_add(&a, 6000000000LL);
  long long v2 = atomic_load(&a);
  long long o3 = atomic_fetch_sub(&a, 7000000000LL);
  long long v3 = atomic_load(&a);
  long long o4 = atomic_fetch_and(&a, 0x123456789ALL);
  long long o5 = atomic_fetch_or(&a, 0x2000000001LL);
  long long o6 = atomic_fetch_xor(&a, 0x1000000000LL);
  long long v4 = atomic_load(&a);
  long long o7 = atomic_fetch_add(&a, -3000000000LL);
  long long v5 = atomic_load(&a);
  long long o8 = atomic_exchange(&a, 9000000000LL);
  long long v6 = atomic_load(&a);
  printf("%lld %lld %lld %lld %lld %lld %lld %lld %lld %lld %lld %lld %lld %lld\n", o1, v1, o2, v2, o3, v3, o4, o5, o6, v4, o7, v5, o8, v6);
  return 0;
}
'''

PROBES['MAC_paste'] = r'''
#include <stdio.h>
#define CAT(a,b) a##b
#define XCAT(a,b) CAT(a,b)
int main(void){ int CAT(x,1)=5; int XCAT(y,2)=6; printf("%d %d\n", x1, y2); return 0; }
'''

PROBES['MAC_has_include'] = r'''
#include <stdio.h>
int main(void){
#if __has_include(<stdio.h>)
  printf("yes\n");
#else
  printf("no\n");
#endif
  return 0;
}
'''

PROBES['MAC_has_include_local'] = r'''
#include <stdio.h>
int main(void){
#if __has_include("t5_local_hdr.h")
  printf("local yes\n");
#else
  printf("local no\n");
#endif
  return 0;
}
'''

PROBES['MAC_has_include_missing'] = r'''
#include <stdio.h>
int main(void){
#if __has_include(<sys/definitely_no_such_header_xyz.h>)
  printf("prefixed missing yes\n");
#else
  printf("prefixed missing no\n");
#endif
#if __has_include(<definitely_no_such_header_xyz.h>)
  printf("plain missing yes\n");
#else
  printf("plain missing no\n");
#endif
#if __has_include("definitely_no_such_header_xyz.h")
  printf("quoted missing yes\n");
#else
  printf("quoted missing no\n");
#endif
#if __has_include(<stdio.h>)
  printf("stdio yes\n");
#else
  printf("stdio no\n");
#endif
  return 0;
}
'''

extra_header = OUT + r'\t5_local_hdr.h'
open(extra_header, 'w', encoding='utf-8').write('#define LOCAL_HDR_OK 1\n')
# gcc oracle shim for C11 <threads.h> (MinGW gcc 14 lacks threads.h; map to winpthreads)
shim_dir = os.path.join(OUT, 'gccshim')
os.makedirs(shim_dir, exist_ok=True)
open(os.path.join(shim_dir, 'threads.h'), 'w', encoding='utf-8').write(r'''
#ifndef _GCC_SHIM_THREADS_H
#define _GCC_SHIM_THREADS_H
#include <pthread.h>
#include <stdlib.h>
typedef pthread_t thrd_t;
typedef pthread_mutex_t mtx_t;
typedef pthread_cond_t cnd_t;
typedef unsigned int tss_t;
typedef void (*tss_dtor_t)(void *);
typedef int (*thrd_start_t)(void *);
typedef int once_flag;
enum { thrd_success = 0, thrd_busy = 1, thrd_error = 2, thrd_nomem = 3, thrd_timedout = 4 };
enum { mtx_plain = 0, mtx_recursive = 1, mtx_timed = 2 };
#define ONCE_FLAG_INIT 0
typedef struct { thrd_start_t f; void *a; } __shim_box;
static void *__shim_tramp(void *p) { __shim_box *b = (__shim_box *)p; int r = b->f(b->a); free(b); return (void *)(long long)r; }
static int thrd_create(thrd_t *t, thrd_start_t f, void *a) { __shim_box *b = malloc(sizeof *b); b->f = f; b->a = a; return pthread_create(t, 0, __shim_tramp, b) ? thrd_error : thrd_success; }
static int thrd_join(thrd_t t, int *r) { void *v = 0; pthread_join(t, &v); if (r) *r = (int)(long long)v; return thrd_success; }
static int mtx_init(mtx_t *m, int ty) { (void)ty; return pthread_mutex_init(m, 0) ? thrd_error : thrd_success; }
static void mtx_destroy(mtx_t *m) { pthread_mutex_destroy(m); }
static int mtx_lock(mtx_t *m) { return pthread_mutex_lock(m) ? thrd_error : thrd_success; }
static int mtx_unlock(mtx_t *m) { return pthread_mutex_unlock(m) ? thrd_error : thrd_success; }
static int cnd_init(cnd_t *c) { return pthread_cond_init(c, 0) ? thrd_error : thrd_success; }
static void cnd_destroy(cnd_t *c) { pthread_cond_destroy(c); }
static int cnd_signal(cnd_t *c) { return pthread_cond_signal(c) ? thrd_error : thrd_success; }
static int cnd_broadcast(cnd_t *c) { return pthread_cond_broadcast(c) ? thrd_error : thrd_success; }
static int cnd_wait(cnd_t *c, mtx_t *m) { return pthread_cond_wait(c, m) ? thrd_error : thrd_success; }
static int tss_create(tss_t *k, tss_dtor_t d) { (void)d; *k = 0; return thrd_success; }
static void tss_delete(tss_t k) { (void)k; }
static void *tss_get(tss_t k) { (void)k; return 0; }
static int tss_set(tss_t k, void *v) { (void)k; (void)v; return thrd_success; }
#endif
''')

def run(cmd, env=None, cwd=None):
    p = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace', env=env, cwd=cwd)
    return p.returncode, (p.stdout or ''), (p.stderr or '')

env = os.environ.copy()
for k in list(env):
    if k.startswith('QCC_DBG') or k in ('QCC_CODEGEN','QCC_DUMP'):
        env.pop(k)
env['QCC_RT_PATH'] = os.path.join(ROOT, 'srclib', 'qcc_rt.c')

results = []
for name, src in PROBES.items():
    f = os.path.join(OUT, name + '.c')
    open(f, 'w', encoding='utf-8').write(src)
    # gcc oracle
    gexe = os.path.join(OUT, name + '.gcc.exe')
    grc_c, gout_c, gerr_c = run(['gcc', '-O0', '-pthread', '-I', shim_dir, f, '-o', gexe])
    if grc_c != 0:
        grc = 'CCFAIL'; gout = ''; gerr = gerr_c
    else:
        grc, gout, gerr = run([gexe])
    # qcc (link mode, cwd contains local header via include? pass -I header dir? qcc -I takes file; quoted include searches source dir)
    qexe = os.path.join(OUT, name + '.qcc.exe')
    qrc_c, qout_c, qerr_c = run([CC, f, '-o', qexe], env=env)
    if qrc_c != 0:
        qrc = 'CCFAIL'; qout = ''
    else:
        qrc, qout, qerr = run([qexe])
    ok = (grc_c == qrc_c == 0 and grc == qrc and gout == qout)
    results.append((name, ok, grc_c, qrc_c, grc, qrc, gout.strip(), qout.strip(), (qout_c+qerr_c).strip().replace('\n',' | ')[:500]))
    print(f"{name:28s} ok={ok} gcc_rc={grc} qcc_rc={qrc} qcc_cc={qrc_c} gcc_out={gout.strip()!r} qcc_out={qout.strip()!r}")
    if not ok:
        print('   qcc_err:', (qout_c+qerr_c).strip().replace('\n',' | ')[:500])

open(os.path.join(OUT, 'summary.txt'), 'w', encoding='utf-8').write('\n'.join(
    f"{n}\t{'PASS' if ok else 'FAIL'}\tgcc_rc={grc}\tqcc_rc={qrc}\tqcc_cc={qrc_c}\tgcc_out={gout!r}\tqcc_out={qout!r}\tmsg={msg}"
    for (n, ok, grc_c, qrc_c, grc, qrc, gout, qout, msg) in results))
print('SUMMARY', sum(1 for r in results if r[1]), '/', len(results), 'OUT', OUT)
