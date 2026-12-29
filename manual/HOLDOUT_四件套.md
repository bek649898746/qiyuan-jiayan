# HOLDOUT 四件套（G1.6 · 2026-12-20）

> 路线 v2 G1.6：holdout 四件套 = **来源 + 存放 + 换批 + 污染审计**；13 套公开语料**已污染**（全公开、已被逐文件引用）⟹ 先做引用审计，再定新 holdout。
> 路线 v3 Gate 3.2：holdout 2–3 套（**请大哥定哪几套**）｜ holdout **不进 AI 可读路径**；引用审计先做。Gate 3.3：13 套公开语料**永不作 holdout**（明文登记）。
> 机器可读清单：`holdout/holdout_manifest.json`；审计脚本：`scripts/holdout_audit.py`；审计报告：`manual/HOLDOUT污染审计.md`。

## 1. 来源（source）

- 新 holdout 必须来自**独立上游开源 C 项目**，与仓库共享的 13 套公开语料（lua / zlib / libpng / libjpeg / redis / curl / sqlite / tcc / cpython / ffmpeg / openssl / git / pg）**无交集**，且仓库跟踪文件历史上从未引用。
- 候选池（`holdout_manifest.json` `sources.candidates`，均为 `proposed_pending_signoff`）：`pcre2`（BSD-3-Clause）、`brotli`（MIT）、`mbedtls`（Apache-2.0）。
- **具体选哪 2–3 套 = 待大哥口径裁定**（路线 v3 Gate 3.2 原文「请大哥定哪几套」）；裁定后由审计侧在仓库外获取，记入 `sha256` 与许可证，计入批次。
- 仓库不预置 holdout 源码（`git ls-files` 无 holdout 源码；`git grep -in holdout` 仅清单/政策/审计/施工单）。

## 2. 存放（storage）

- 存放根：`storage_root = D:\holdout_private`（仓库外；`in_repo=false`；`ai_readable_path=false`）。
- 仓库里只留**元数据**：`holdout/holdout_manifest.json`（清单）、本政策、`manual/HOLDOUT污染审计.md`（引用审计）。`holdout/` 下不得出现源码（`scripts/holdout_audit.py` 会 fail-closed 拒绝非元数据扩展名）。
- 评估时由审计侧把 holdout 挂到独立目录、只把「结果日志 + 哈希」回填；模型/AI 可读路径（仓库工作区、`grep` 可扫的跟踪文件）看不到 holdout 源码。

## 3. 换批（rotation）

- 规则：`max_uses_per_set = 1`（一套 holdout 只用于一次评估窗），`reserve_min = 2`（至少保留 2 套未用储备）；发生公开引用/泄露/进入仓库即标 **burned** 换下一批。
- 13 套公开语料已全部登记进 `rotation.burned`（明文：**永不作 holdout**，路线 v3 Gate 3.3）。
- 当前批次 `batch = null`（候选待大哥裁定；裁定后写入批次号与日期）。

## 4. 污染审计（contamination audit）

- 工具：`python -X utf8 scripts/holdout_audit.py --write`
  1. 引用审计 13 套公开语料：统计每套 `.c` 文件数、被仓库 `git ls-files` 文本引用的 `.c` 文件名词元数、提及套名的跟踪文件数 ⟹ 判 `contaminated=YES/NO`；
  2. 清单合规：四段齐全、候选不与 13 套重名、`storage_root` 在仓库外、`rotation.burned` ≥13、`holdout/` 仅元数据；
  3. 输出 `manual/HOLDOUT污染审计.md`（表格）。
- 2026-12-20 实测：13/13 套全部 `contaminated=YES`（逐文件引用/套名引用均有据）；`HOLDOUT_AUDIT PASS`。
- 新 holdout 上线前置：① `holdout_manifest.json` 填入裁定批次与 `sha256`；② 再跑 `holdout_audit.py --write` 全绿；③ 审计侧独立留存获取与哈希记录。

## 5. 明确不做

- ❌ 拿 13 套公开语料当 holdout（已污染；红线）。
- ❌ 把 holdout 源码放进仓库或 AI 可读路径。
- ❌ 在未获大哥裁定的情况下把候选池写成「已定 holdout 批次」（本清单如实记 `pending_signoff`）。
