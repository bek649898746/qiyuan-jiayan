# -*- coding: utf-8 -*-
"""check_switch_table —— S-5 稠密 switch 相对跳转表判据（探针 + 汇编形态 + 运行真值 + -c/jyld）。

覆盖施工表 批次1 S-5：
  ① 5 个稠密 case（dense5 / fall / neg / nodef / table_loop）`-S` 产物含 间跳 与 ≥5 个 无操作3 槽；
  ② 4 个稠密 case（dense4）与 稀疏 case（sparse）仍走比较链（无 间跳 / 无 无操作3）；
  ③ 运行真值：fallthrough / default / 负值 / 稀疏 / 无 default / 循环内 switch 与期望输出逐字一致；
  ④ `-c` 可编 + jyld 链接后运行真值一致（对象模式 call/pop 表基 + 相对跳槽重定位）；
  ⑤ `-S` 产物 @QCCMETA 覆盖 100%（check_ir_meta.check_meta）。

用法: python scripts/check_switch_table.py [--cc qcc_zh_seed.exe]
退出码: 0 = PASS；1 = FAIL；2 = 环境未就绪。
"""
import argparse
import os
import re
import subprocess
import sys
import tempfile

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

SRC = r'''#include <stdio.h>
static int dense5(int x){ switch(x){ case 1:return 11; case 2:return 22; case 3:return 33; case 4:return 44; case 5:return 55; default:return 99; } }
static int dense4(int x){ switch(x){ case 1:return 11; case 2:return 22; case 3:return 33; case 4:return 44; default:return 99; } }
static int fall(int x){ int r=0; switch(x){ case 0:r=1; case 1:r=r+10; case 2:r=r+100; break; case 3:r=7; break; case 4:r=8; break; default:r=5; break; } return r; }
static int neg(int x){ switch(x){ case -2:return 20; case -1:return 10; case 0:return 0; case 1:return 1; case 2:return 2; default:return -1; } }
static int sparse(int x){ switch(x){ case 1:return 1; case 100:return 2; case 1000:return 3; case 10000:return 4; case 100000:return 5; default:return 0; } }
static int nodef(int x){ int r=0; switch(x){ case 10:r=10; break; case 11:r=11; break; case 12:r=12; break; case 13:r=13; break; case 14:r=14; break; } return r+1; }
static int table_loop(int n){ int s=0; for(int i=0;i<n;i++){ switch(i%5){ case 0:s+=1; break; case 1:s+=2; break; case 2:s+=4; break; case 3:s+=8; break; case 4:s+=16; break; } } return s; }
int main(void){
    int sum=0;
    for(int i=-3;i<=7;i++) sum += dense5(i)+dense4(i);
    for(int i=-1;i<=6;i++) sum += fall(i)*3 + neg(i)*5 + sparse(i)*7 + nodef(i)*11;
    sum += table_loop(17);
    printf("SUM %d d5 %d %d %d %d %d %d d4 %d %d d4s %d\n", sum,
        dense5(-1), dense5(1), dense5(2), dense5(3), dense5(4), dense5(5),
        dense4(1), dense4(9), dense4(2));
    return 0;
}
'''
EXPECT = 'SUM 2851 d5 99 11 22 33 44 55 d4 11 99 d4s 22'


def run(cmd, timeout=120, env=None, cwd=None):
    return subprocess.run(cmd, capture_output=True, timeout=timeout, env=env, cwd=cwd)


def func_asm(text, name):
    m = re.search(r'\n' + re.escape(name) + r':\n', text)
    if not m:
        return ''
    rest = text[m.end():]
    m2 = re.search(r'\n[A-Za-z_][A-Za-z0-9_]*:\n', rest)
    return rest[:m2.start()] if m2 else rest


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.path.join(ROOT, 'qcc_zh_seed.exe'))
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(ROOT, a.cc)
    if not os.path.exists(cc):
        print('[FAIL] 环境未就绪: 找不到编译器 %s' % cc)
        return 2
    w = tempfile.mkdtemp(prefix='qcc_swtab_')
    src = os.path.join(w, 's.c')
    open(src, 'w', encoding='utf-8').write(SRC)
    fails = []

    exe = os.path.join(w, 's.exe')
    r = run([cc, src, '-o', exe], cwd=ROOT)
    if r.returncode != 0:
        fails.append('-o 编译失败 rc=%d %s' % (r.returncode, r.stderr.decode('utf-8', 'replace')[:200]))
    else:
        r2 = run([exe], timeout=30)
        out = r2.stdout.decode('utf-8', 'replace').strip()
        if r2.returncode != 0 or out != EXPECT:
            fails.append('运行真值不符 rc=%d 实得=%r 期望=%r' % (r2.returncode, out[:200], EXPECT))

    asm_out = os.path.join(w, 's.s')
    rs = run([cc, '-S', src, '-o', asm_out], cwd=ROOT)
    if rs.returncode != 0 or not os.path.exists(asm_out + '.asm'):
        fails.append('-S 编译失败 rc=%d' % rs.returncode)
    else:
        text = open(asm_out + '.asm', encoding='utf-8', errors='replace').read()
        tab_fns = ['dense5', 'fall', 'neg', 'nodef', 'table_loop']
        cmp_fns = ['dense4', 'sparse']
        for fn in tab_fns:
            seg = func_asm(text, fn)
            if '间跳' not in seg or seg.count('无操作3') < 5:
                fails.append('%s 未走跳转表 (间跳=%d 无操作3=%d)' % (fn, seg.count('间跳'), seg.count('无操作3')))
        for fn in cmp_fns:
            seg = func_asm(text, fn)
            if '间跳' in seg or '无操作3' in seg or ('比帧立' not in seg and '比较32' not in seg):
                fails.append('%s 应仍走比较链 (间跳=%d 无操作3=%d)' % (fn, seg.count('间跳'), seg.count('无操作3')))
        try:
            sys.path.insert(0, os.path.join(ROOT, 'scripts'))
            os.chdir(ROOT)
            import check_ir_meta as cim
            ok, msgs = cim.check_meta(text)
            if not ok:
                fails.append('@QCCMETA 覆盖不合: %s' % (str(msgs)[:200],))
        except Exception as e:
            fails.append('@QCCMETA 检查异常: %s' % e)

    # -c + jyld
    obj = os.path.join(w, 's.o')
    rc = run([cc, '-c', src, '-o', obj], cwd=ROOT)
    if rc.returncode != 0 or not os.path.exists(obj):
        fails.append('-c 编译失败 rc=%d' % rc.returncode)
    else:
        jyld = os.path.join(ROOT, 'srclib', 'jyld.exe')
        if os.path.exists(jyld):
            exe2 = os.path.join(w, 's_c.exe')
            rl = run([jyld, '-o', exe2, obj], cwd=ROOT)
            if rl.returncode != 0 or not os.path.exists(exe2):
                fails.append('-c + jyld 链接失败 rc=%d %s' % (rl.returncode, rl.stderr.decode('utf-8', 'replace')[:200]))
            else:
                r2 = run([exe2], timeout=30)
                out2 = r2.stdout.decode('utf-8', 'replace').strip()
                if r2.returncode != 0 or out2 != EXPECT:
                    fails.append('-c+jyld 运行真值不符 rc=%d 实得=%r' % (r2.returncode, out2[:200]))

    if fails:
        print('[FAIL] S-5 switch 跳转表判据: %d 项' % len(fails))
        for f in fails:
            print('   - ' + f)
        return 1
    print('[PASS] S-5 switch 跳转表: dense5/fall/neg/nodef/table_loop 走 间跳+无操作3 表槽; dense4/sparse 仍比较链; '
          '运行真值=%r; -c+jyld 一致; @QCCMETA 覆盖 100%%' % EXPECT)
    return 0


if __name__ == '__main__':
    sys.exit(main())
