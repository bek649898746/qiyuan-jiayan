#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""check_ir_ctor26_retcvt.py —— IR 态26 免解地址口径 + 抽返 浮→整 判据（R9 CTOR26ADDR + RETCVT）

背景（2026-12-23 虾米 · R9 根治，两处 R5 解除 抽调/抽返 T4 后暴露的 IR 回放差异）：
  A. 态26 免解块（原 L19396）：「免解=1 是地址口径（legacy 码生成免解引用=1 / 内存地址()）」
     R9 原块放行「指针场&&无子链 且 父非 抽取址/抽载态25/26/27」的例外 ⟹ `&ctx->inputs[idx]->outcfg.formats`
     （avf_concat query_formats，态26 父=抽载态4）多一条 `mov (%rax),%rax`（3 个 ffmpeg 文件 DIFF）。
     R9 修：免解=1 一律返（只算地址不载值）；值消费（免解=0）走下方按宽载。
     R21 修（CTOR26PFIELD）：legacy `例 节点_成员` 嵌套链在地址口径下对**指针字段作数组基**
       （`!初壹 && !正五 && 宽==8 && !末凶一 && 字段是否指`）仍发 `缓劣` 载指针值
       （redis module.c `ctx.module->loadmod->argv[i] = ...`，`robj **argv` 成员作下标基：
        legacy 多一次 `mov (%rax),%rax`，IR 因 免解=1 少载）。用登记期快照 `免解取址[]`
       区分取址(&)语境（免解一律返）与非取址的指针场下标基（按宽载），两路都 SAME。
  B. 抽返 浮→整 转换（原 L21770）：原只判 `半次一==8` 否则 现简；legacy L45459 多级判据
     （间六==8 / 查返宽==8 / 空列||查返无符 → 长对/浮转整无64；否则 现简）⟹ uint8_t 返回
     浮点表达式（transform.c interpolate_bilinear、vf_chromakey do_chromakey_pixel）legacy 长对(rax) vs IR 现简(eax)。
     修：与 legacy 逐字同源。

判据（全部通过才 PASS）：
  S1 静态防回退：主源含 R9 CTOR26ADDR / R9 RETCVT / R21 CTOR26PFIELD 标注与 免解取址 快照
  B1 transform.c interpolate_bilinear 复刻（uint8_t 返回 浮表达式）legacy vs IR 逐字节相同
  B2 回归：unsigned char 返回 `x * 2.0f`（现简路径）legacy vs IR 相同
  B3 指针字段作下标基（typedef 结构体双指针成员 `robj **argv`，redis module.c 复刻）legacy vs IR 逐字节相同
  A1/A2/A3（可选：若本机有 FFmpeg-n6.1.1 语料）libavfilter avf_concat.c / transform.c / vf_chromakey.c
        legacy vs IR `-c` 产物逐字节相同（无 FFmpeg 语料时 SKIP）
  F1 `check_ir_owns_codegen.py` 16 条全绿 · F2 `check_ir_forms.py` 25/25 形态族逐字节一致

用法：python scripts\\check_ir_ctor26_retcvt.py [--cc qcc_zh_v2.exe]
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
FF_DIR = r'D:\qiyuan_home\corpus\FFmpeg-n6.1.1'

CASES = [
    ('B1_interp_bilinear', r'''typedef unsigned char uint8_t;
#define PIXEL(img, x, y, w, h, stride, def) \
    ((x) < 0 || (y) < 0) ? (def) : \
    (((x) >= (w) || (y) >= (h)) ? (def) : \
     img[(x) + (y) * (stride)])
#define INTERPOLATE_METHOD(name) static uint8_t name(float x, float y, const uint8_t *src, int width, int height, int stride, uint8_t def)
INTERPOLATE_METHOD(interpolate_bilinear)
{
    int x_c, x_f, y_c, y_f;
    int v1, v2, v3, v4;
    if (x < -1 || x > width || y < -1 || y > height) { return def; }
    else {
        x_f = (int)x;
        x_c = x_f + 1;
        y_f = (int)y;
        y_c = y_f + 1;
        v1 = PIXEL(src, x_c, y_c, width, height, stride, def);
        v2 = PIXEL(src, x_c, y_f, width, height, stride, def);
        v3 = PIXEL(src, x_f, y_c, width, height, stride, def);
        v4 = PIXEL(src, x_f, y_f, width, height, stride, def);
        return (v1*(x - x_f)*(y - y_f) + v2*((x - x_f)*(y_c - y)) +
                v3*(x_c - x)*(y - y_f) + v4*((x_c - x)*(y_c - y)));
    }
}
'''),
    ('B2_u8_float_mul', r'''unsigned char f(float x){ return x * 2.0f; }
'''),
    ('B3_ptrfield_index_base', r'''struct RedisObject { int refcount; void *ptr; };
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
'''),
]


def sha(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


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
    print('  IR 态26 免解地址口径 + 抽返 浮→整 判据（R9 CTOR26ADDR + RETCVT）')
    print(f'  编译器: {exe}')
    print('=' * 74)

    src = open(MAIN, encoding='utf-8').read()
    ok_s = ('R9 CTOR26ADDR' in src and 'R9 RETCVT' in src
            and 'R21 CTOR26PFIELD' in src and '免解取址' in src
            and '免解取址[节] == 0' in src)
    if not ok_s:
        bad += 1
    print('%-4s %-24s %s' % ('PASS' if ok_s else 'FAIL', 'S1_旧块已改',
                             '态26 免解 取址速返 + 指针场非取址下标基补载（R21）+ 抽返 浮→整 同源 legacy' if ok_s else '未找到 R9/R21 标注或免解取址快照'))

    tmp = tempfile.mkdtemp(prefix='irctor26_', dir=os.environ.get('TEMP'))
    for name, body in CASES:
        p = os.path.join(tmp, name + '.c')
        with open(p, 'w', encoding='utf-8', newline='\n') as f:
            f.write(body)
        lo = os.path.join(tmp, name + '.lg.o')
        io_ = os.path.join(tmp, name + '.ir.o')
        r1, o1 = run_cc(exe, [p, '-c', '-o', lo])
        r2, o2 = run_cc(exe, [p, '-c', '-o', io_], {_QCGEN: 'ir'})
        if r1 != 0 or r2 != 0:
            bad += 1
            print('FAIL %-24s 编译失败 lg=%d ir=%d  %s' % (name, r1, r2, (o2 or o1)[:120]))
            continue
        h1, h2 = sha(lo), sha(io_)
        ok = h1 == h2
        if not ok:
            bad += 1
        print('%-4s %-24s LG=%s IR=%s' % ('PASS' if ok else 'FAIL', name, h1[:12], h2[:12]))

    # A 类（可选：本机 FFmpeg 语料存在时）
    if os.path.isdir(FF_DIR):
        flags = ['-I', os.path.join(r'D:\qiyuan_home\corpus', 'ffmpeg_compat.h'),
                 '-D', '_WIN32=1', '-D', 'HAVE_AV_CONFIG_H=1']
        for name, rel in (('A1_avf_concat', 'libavfilter/avf_concat.c'),
                          ('A2_transform', 'libavfilter/transform.c'),
                          ('A3_vf_chromakey', 'libavfilter/vf_chromakey.c')):
            sp = os.path.join(FF_DIR, rel.replace('/', os.sep))
            if not os.path.isfile(sp):
                print('SKIP %-24s 语料缺失' % name)
                continue
            lo = os.path.join(tmp, name + '.lg.o')
            io_ = os.path.join(tmp, name + '.ir.o')
            r1, o1 = run_cc(exe, [sp, '-c', '-o', lo] + flags)
            r2, o2 = run_cc(exe, [sp, '-c', '-o', io_] + flags, {_QCGEN: 'ir'})
            if r1 != 0 or r2 != 0:
                bad += 1
                print('FAIL %-24s 编译失败 lg=%d ir=%d  %s' % (name, r1, r2, (o2 or o1)[:100]))
                continue
            h1, h2 = sha(lo), sha(io_)
            ok = h1 == h2
            if not ok:
                bad += 1
            print('%-4s %-24s LG=%s IR=%s' % ('PASS' if ok else 'FAIL', name, h1[:12], h2[:12]))
    else:
        print('SKIP %-24s 本机无 FFmpeg 语料（CI 以 B1 最小载体验证）' % 'A1..A3_ffmpeg')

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
        print('[通过 PASS] IR 态26 免解地址口径 + 抽返 浮→整 判据全绿（S1/B1/B2/A1..A3/F1/F2）')
        return 0
    print(f'[FAIL] 失败 {bad} 项')
    return 1


if __name__ == '__main__':
    sys.exit(main())
