# HOLDOUT 污染审计（G1.6 · 生成自 `scripts/holdout_audit.py`）

> 口径：对 13 套公开语料做引用审计 —— 只要其 .c 文件名/套名出现在仓库跟踪文件中，即判 **contaminated**，永不作为 holdout。
> 复跑：`python -X utf8 scripts/holdout_audit.py --write`

| 公开语料 | 根目录 | .c 文件数 | 被仓库提及的 .c 文件名词元 | 提及套名的跟踪文件数 | contaminated |
|:--|:--|--:|--:|--:|:--|
| lua | `D:\qiyuan_home\corpus\lua-5.4.7` | 59 | 54 | 1186 | **YES** |
| zlib | `D:\qiyuan_home\corpus\zlib-1.3.1` | 64 | 16 | 947 | **YES** |
| libpng | `D:\qiyuan_home\corpus\libpng-1.6.43` | 75 | 18 | 546 | **YES** |
| libjpeg | `D:\qiyuan_home\corpus\libjpeg-turbo-3.0.3` | 153 | 94 | 626 | **YES** |
| redis | `D:\qiyuan_home\corpus\redis-7.2.5\src` | 110 | 102 | 621 | **YES** |
| curl | `D:\qiyuan_home\corpus\curl-curl-8_9_1\lib` | 170 | 134 | 912 | **YES** |
| sqlite | `D:\qiyuan_home\corpus\sqlite-amalgamation-3530400\sqlite-amalgamation-3530400` | 2 | 2 | 780 | **YES** |
| tcc | `D:\qiyuan_home\corpus\tinycc-release_0_9_27` | 161 | 31 | 676 | **YES** |
| cpython | `D:\qiyuan_home\corpus\cpython-3.12.5` | 366 | 142 | 480 | **YES** |
| ffmpeg | `D:\qiyuan_home\corpus\FFmpeg-n6.1.1` | 3061 | 1123 | 838 | **YES** |
| openssl | `D:\qiyuan_home\corpus\openssl-openssl-3.3.1` | 1553 | 81 | 956 | **YES** |
| git | `C:\Users\Administrator\Desktop\git-2.45.2` | 587 | 431 | 157 | **YES** |
| pg | `D:\qiyuan_home\corpus\postgres-REL_16_4` | 1395 | 151 | 16 | **YES** |

## 清单合规（holdout 四件套）

- `holdout/holdout_manifest.json`：来源 / 存放 / 换批 / 污染审计四段 — PASS
- holdout 源码不入仓 / storage_root 在仓库外（非 AI 可读路径）/ 候选不与 13 套重名 — PASS
