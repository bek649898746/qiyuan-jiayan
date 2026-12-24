#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""qcc_codegen —— `QCC_CODEGEN` 环境变量的唯一真源（G1.4 收口 · 2026-12-20）。

背景：六审计终审（路线 v2 G1.4）指出 `scripts/*.py` 里有 176 个文件各自硬编码
`QCC_CODEGEN` 字面量（点状调用），没有统一出口。本模块是唯一允许出现该字面量的
脚本文件；其余脚本一律 `from qcc_codegen import ENV_VAR as _QCC_CODEGEN`。

口径：
  · 默认后端 = legacy（环境变量不设）；
  · `ir` 后端 = 候选（须通过「自举」否决条件才可晋升为真源，见 manual/真源决策表.md）；
  · 任何脚本不得再散写变量名字面量，也不得自建第二份定义。
"""

import os

ENV_VAR = 'QCC_CODEGEN'
IR = 'ir'
LEGACY = 'legacy'


def env_legacy(base=None):
    """返回一份清除了 codegen 开关的环境字典（默认 legacy 后端）。"""
    e = dict(os.environ if base is None else base)
    e.pop(ENV_VAR, None)
    return e


def env_ir(base=None, mode=IR):
    """返回一份打开了 codegen 开关的环境字典（IR 候选后端）。"""
    e = dict(os.environ if base is None else base)
    e[ENV_VAR] = mode
    return e


def clear(env):
    """就地清除 codegen 开关，返回同一 env。"""
    env.pop(ENV_VAR, None)
    return env


def set_mode(env, mode=IR):
    """就地设置 codegen 模式，返回同一 env。"""
    env[ENV_VAR] = mode
    return env
