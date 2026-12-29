# -*- coding: utf-8 -*-
"""ir_tool_build.py — R3 缺件按需构建（clean 检出可复现）

背景（审计第九轮 / 施工单 R3）：
  `run_ir_checks` 里 `check_ir_step4_link` / `check_ir_static_member_link` 默认吃
  仓库根的 `jyld.exe` 与 `lib/qcc_rt.obj`；两者是构建产物（`.gitignore` 忽略），
  clean checkout 没有 ⟹ 判据直接 `[ERR] 缺件` 红。二者均可由 tracked 源确定性重建：
    - `jyld.exe`     ← `gcc -O2 -Wall -Werror srclib/jyld.c -o jyld.exe`（README / scripts/build.ps1）
    - `lib/qcc_rt.obj` ← `<cc> -c seed/qcc_rt.c -o lib/qcc_rt.obj`（scripts/build_rt.ps1；QCC_RT_PATH=seed/qcc_rt.c）
  本模块只在缺件时构建（已有产物沿用），构建失败响亮返回非 0 错误，不静默 SKIP。
"""
import os
import subprocess


def ensure_jyld(root):
    """缺 `jyld.exe` 时用 gcc 从 tracked `srclib/jyld.c` 构建；返回路径（失败抛 RuntimeError）。"""
    p = os.path.join(root, 'jyld.exe')
    if os.path.exists(p):
        return p
    r = subprocess.run(['gcc', '-O2', '-Wall', '-Werror', 'srclib/jyld.c', '-o', p],
                       cwd=root, capture_output=True)
    if r.returncode != 0 or not os.path.exists(p):
        err = ((r.stdout or b'') + (r.stderr or b'')).decode('utf-8', 'replace')
        raise RuntimeError('按需构建 jyld.exe 失败 rc=%d: %s' % (r.returncode, err[-400:]))
    return p


def ensure_rt_obj(root, cc):
    """缺 `lib/qcc_rt.obj` 时用当前编译器从 tracked `seed/qcc_rt.c` 按 build_rt.ps1 同法构建。"""
    p = os.path.join(root, 'lib', 'qcc_rt.obj')
    if os.path.exists(p):
        return p
    os.makedirs(os.path.dirname(p), exist_ok=True)
    env = dict(os.environ)
    env['QCC_RT_PATH'] = os.path.join(root, 'seed', 'qcc_rt.c')
    r = subprocess.run([cc, '-c', os.path.join('seed', 'qcc_rt.c'), '-o', p],
                       cwd=root, env=env, capture_output=True)
    if r.returncode != 0 or not os.path.exists(p):
        err = ((r.stdout or b'') + (r.stderr or b'')).decode('utf-8', 'replace')
        raise RuntimeError('按需构建 lib/qcc_rt.obj 失败 rc=%d: %s' % (r.returncode, err[-400:]))
    return p
