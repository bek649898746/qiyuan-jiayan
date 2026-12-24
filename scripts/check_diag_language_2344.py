# -*- coding: utf-8 -*-
"""check_diag_language_2344.py — 刀2344 诊断语言闭环判据（行号 / 撞词 / 错误位置）.

覆盖本轮修掉的诊断语言缺陷族：
  ① 预处理器 `#包含` 缺文件行号：顶层任意行、嵌套头自身行、#错误 行号 —— 不得为负 / 偏 1 / 指内部前插行；
     每个诊断必须给准确用户源行号（redis server.h:54 类负行号回归探针）。
  ② `typedef` 类型名 / 基础类型词 / 结构词 作别名/变量名：不再静默吞掉或报误导性 A1001/A1004，
     统一 A9001 + 明确中文文案；合法标识符（节甲 / 分号 / 包含）与正常声明不误报。
  ③ A1004 缺分号诊断中的行号须为用户行号（不得报内部绝对行号）。

用法: python scripts/check_diag_language_2344.py --cc qcc_zh_v1.exe
退出码: 0 = 全过；1 = 有违例
"""
import argparse
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from qcc_tmp import tmp_dir  # noqa: E402

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cc", default="qcc_zh_v1.exe")
    a = ap.parse_args()
    cc = a.cc if os.path.isabs(a.cc) else os.path.join(ROOT, a.cc)
    if not os.path.exists(cc):
        print("[ERR] 缺件: %s" % cc)
        return 2
    d = tmp_dir("diag2344")
    env = dict(os.environ)
    env["QCC_RT_PATH"] = os.path.join(ROOT, "srclib", "qcc_rt.c")
    bad = []

    def build(name, src, json_mode=False, out_exe=False):
        p = os.path.join(d, name)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, "w", encoding="utf-8", newline="\n").write(src)
        args = [cc, p, "-c", "-o", p + ".o"] if not out_exe else [cc, p, "-o", p + ".exe"]
        if json_mode:
            args.insert(1, "--diagnostics=json")
        r = subprocess.run(args, capture_output=True, timeout=60, env=env, cwd=d)
        txt = (r.stdout + r.stderr).decode("utf-8", "replace")
        return p, r.returncode, txt

    def expect_pp_line(tag, name, src, want_line, want_code, want_sub):
        p, rc, txt = build(name, src)
        line_ok = (("第%d行" % want_line) in txt) or (("行 %d" % want_line) in txt)
        ok = (rc != 0 and line_ok and want_code in txt
              and want_sub in txt and not re.search(r"第-\d+行", txt))
        print("%-28s rc=%-3s 第%d行=%s 码=%s 文案=%s  %s" % (
            tag, rc, want_line, line_ok, want_code in txt,
            want_sub in txt, "PASS" if ok else "FAIL"))
        if not ok:
            bad.append("%s: rc=%s 期望 第%d行 %s 含 '%s'；实得: %s" % (
                tag, rc, want_line, want_code, want_sub,
                txt.strip().splitlines()[-1][:180] if txt.strip() else "(空)"))

    def expect_json_err(tag, name, src, want_line, want_code, want_sub, forbid=()):
        p, rc, txt = build(name, src, json_mode=True)
        line = None
        code = ""
        msg = ""
        try:
            j = json.loads(txt[txt.find("{"):])
            di = j["diagnostics"][0]
            code = di.get("code", "")
            line = di.get("loc", {}).get("line")
            msg = di.get("message", "")
        except Exception:
            pass
        ok = (rc != 0 and line == want_line and code == want_code
              and want_sub in msg and all(f not in msg for f in forbid))
        print("%-28s rc=%-3s line=%-4s code=%-5s 文案=%s  %s" % (
            tag, rc, line, code, want_sub in msg, "PASS" if ok else "FAIL"))
        if not ok:
            bad.append("%s: rc=%s line=%s code=%s 期望 line=%d %s 含 '%s'；实得: %s" % (
                tag, rc, line, code, want_line, want_code, want_sub, txt.strip()[:200]))

    def expect_ok(tag, name, src, out_sub=None):
        p, rc, txt = build(name, src, out_exe=(out_sub is not None))
        ok = (rc == 0)
        out = ""
        if ok and out_sub is not None:
            rr = subprocess.run([p + ".exe"], capture_output=True, timeout=10)
            out = (rr.stdout + rr.stderr).decode("utf-8", "replace")
            ok = ok and (rr.returncode == 0) and (out_sub in out)
        print("%-28s rc=%-3s out=%r  %s" % (tag, rc, out.strip()[:24], "PASS" if ok else "FAIL"))
        if not ok:
            bad.append("%s: rc=%s 期望 rc=0%s；实得: %s" % (
                tag, rc, (" 且输出含 '%s'" % out_sub) if out_sub else "", txt.strip()[:180]))

    # ① 行号 / 负行号
    for n in (1, 10):
        expect_pp_line("inc_missing_L%d" % n, "inc1_%d.c" % n,
                       "\n" * (n - 1) + '#include "no_such_file.h"\nint main(void){return 0;}\n',
                       n, "#包含", "找不到文件")
    os.makedirs(os.path.join(d, "inc2"), exist_ok=True)
    open(os.path.join(d, "inc2", "h.h"), "w", encoding="utf-8", newline="\n").write(
        "\n" * 5 + "#include <no_such_sys_2344.h>\n")
    expect_pp_line("nested_hdr_L6", "inc2/m.c",
                   '#include "h.h"\nint main(void){return 0;}\n', 6, "#包含", "找不到文件")
    os.makedirs(os.path.join(d, "inc3"), exist_ok=True)
    open(os.path.join(d, "inc3", "h.h"), "w", encoding="utf-8", newline="\n").write(
        "\n" * 53 + "#include <lua.h>\n")
    expect_pp_line("nested_hdr_L54", "inc3/m.c",
                   '#include "h.h"\nint main(void){return 0;}\n', 54, "#包含", "<lua.h>")
    expect_pp_line("hash_error_L3", "err3.c",
                   "int a = 0;\n" * 2 + "#error 2344_probe\nint main(void){return 0;}\n",
                   3, "#错误", "2344_probe")

    # ② 关键字/类型词撞名（JSON 诊断：准确 line + 错误码 + 中文文案）
    expect_json_err("typedef_gou", "kw1.c",
                    "typedef struct { int 甲; } 构;\nint main(void){return 0;}\n",
                    1, "A9001", "typedef 类型名 '构'")
    expect_json_err("typedef_int_gou", "kw2.c",
                    "typedef int 构;\nint main(void){return 0;}\n",
                    1, "A9001", "typedef 类型名 '构'")
    expect_json_err("typedef_void_alias", "kw3.c",
                    "typedef int 空;\nint main(void){return 0;}\n",
                    1, "A9001", "typedef 类型名 '空'")
    expect_json_err("typedef_unsigned_alias", "kw4.c",
                    "typedef int 无符号;\nint main(void){return 0;}\n",
                    1, "A9001", "typedef 类型名 '无'")
    expect_json_err("global_decl_gou", "kw5.c",
                    "int 构;\nint main(void){return 0;}\n",
                    1, "A9001", "结构词/枚词 '构'")
    expect_json_err("global_init_gou", "kw6.c",
                    "int 构 = 1;\nint main(void){return 0;}\n",
                    1, "A9001", "结构词/枚词 '构'")
    expect_json_err("param_gou", "kw7.c",
                    "void f(int 构)\n{ (void)构; }\nint main(void){return 0;}\n",
                    1, "A9001", "类型词/结构词/枚词")
    # ③ A1004 缺分号：纯文本与 JSON 都要报准确用户行 3（gcc 也在 return 所在行报 expected ';'）
    expect_pp_line("missing_semi_L3_plain", "semi2.c",
                   "int main(void){\nint a = 1\nreturn a;\n}\n", 3, "A1004", "行 3")
    expect_json_err("missing_semi_L3_json", "semi3.c",
                    "int main(void){\nint a = 1\nreturn a;\n}\n",
                    3, "A1004", "缺少 分号")
    expect_ok("typedef_ok", "kw_ok1.c",
              "typedef struct { int 甲; } 节甲;\nint main(void){ 节甲 s; s.甲 = 7; return s.甲 - 7; }\n")
    expect_ok("ident_ok", "kw_ok2.c",
              "typedef int 分号;\ntypedef int 包含;\nint main(void){ 分号 a = 1; 包含 b = 2; return a + b - 3; }\n")
    # 合法 typedef 不误报：前置限定符 + struct（ffmpeg matroskadec.c EbmlSyntax）、wchar_t 内建别名词法
    expect_ok("typedef_const_struct_ok", "kw_ok3.c",
              "typedef const struct S { int x; } S;\nint main(void){ return sizeof(S) == 4 ? 0 : 1; }\n")
    expect_ok("typedef_wchar_alias_ok", "kw_ok4.c",
              "typedef unsigned short wchar_t;\nwchar_t w;\nint main(void){ w = 2; return w - 2; }\n")
    # 宏把别名展开成重复类型词（prelude `#define uintmax_t unsigned long long` + stdint.h）属兼容垫片，不报 A9001
    expect_ok("typedef_macro_repeat_ok", "kw_ok5.c",
              "#define intmax_t long long\ntypedef long long intmax_t;\nint main(void){ return 0; }\n")

    if bad:
        print("\n[FAIL] check_diag_language_2344:\n  - " + "\n  - ".join(bad))
        return 1
    print("\n[通过 PASS] check_diag_language_2344：行号/负行号/撞词诊断语言闭环")
    return 0


if __name__ == "__main__":
    sys.exit(main())
