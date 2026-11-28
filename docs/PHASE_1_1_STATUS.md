# Phase 1.1 启动状态与阻塞记录

日期：2026-11-28。分支 `phase1.1-usability`（基线 `f9d926b`）。

本文件按用户第 10 条要求（「遇到局部阻塞时记录原因，继续执行不依赖该项的任务」）记录当前阻塞与已完成事项。

## 1. 阻塞（需要用户提供）

### B-01 · 执行书缺失（阻塞全部工作包划分）

`KNOWLEDGE_OS_PHASE_1_1_EXECUTION.md` 在以下位置均不存在：

- 工程根目录 `E:\Work\Knowledge-OS\Knowledge-OS-Codex\`
- 工作区 `E:\Work\Knowledge-OS\`（递归搜索无结果）
- `%USERPROFILE%\Downloads\`（只有 `KNOWLEDGE_OS_PHASE_1_EXECUTION.md`，即 Phase 1 那本）

影响：工作包编号、验收口径、优先级与交付物清单无法确定。已按用户消息中可独立执行的条目推进，未自行定义工作包编号。

### B-02 · 105 条基准引用的概念库不存在（阻塞召回率与错误链接率）

`G02_BENCH_105.jsonl` 的 105 条用例引用 30 个固定目标（`N01`–`N30`，如 `00000000-0000-4000-8000-000000000013`）。实验库模板只有 10 篇概念卡，且 ID 为随机 UUID。

实测重合：**0 / 30**（`sandbox/eval_suite.py` 的 `bench_integrity`）。

后果：在该状态下计算召回率与错误链接率，得到的 0% / 100% **不是分类器质量信号，而是夹具不匹配**。因此新评测器把这两族标为 `not_measurable` 并给出原因，而不是输出会误导人的数字。

解除条件：需要 30 篇概念参考库（含 `N01`–`N30` 编号与 ID 映射）。仓库中未找到该定义，`sandbox/fixtures/` 下也没有。

## 2. 已完成（不依赖上述阻塞）

### 2.1 第六轮审计 E01-R 已修复

见 `docs/audit/PHASE_1_FIX_ROUND_6.md`。提交 `e032a6c`。

- 人工裁决路径中最新版本副本保存失败后，现在会留下持久待办 `System/conflicts/<id>/pending-observation.json`；
- `recover()` 会扫描并推进该待办（新增 `reobserved` 计数）；
- `resolve_conflict()` 先冲洗待办，解除原先「绑定过期 → 永久拒绝」的死锁；
- 新增 7 项回归（零字节/部分写入/清单失败/重启/恢复前再编辑/笔记删除/旧审批不重放）。

探针实测变化：`latest_recorded_after_three_recovers` false → **true**；`explicit_retry_error` 有报错 → **null**。

### 2.2 评测器重写（用户第 8 条）

`sandbox/eval_suite.py` + `tests/test_eval_suite.py`（7 项回归）。

旧评测器 `sandbox/holdout_eval.py` 的问题：

| 问题 | 说明 |
|---|---|
| 召回与错误链接混为一个布尔 | `link_correct = predicted ⊆ expected`，既包含漏召回也包含错链，无法区分 |
| 无独立安全指标 | 完全没有度量门禁行为 |
| 未使用 105 条基准 | 用的是 40 条 `holdout_cases.jsonl` |
| 静默输出 0% | 夹具不匹配时照样输出 `recall=0`，读数无意义 |

新评测器把四族严格分离，并提供 `bench_integrity` 前置检查：

| 族 | 内容 | 分母 |
|---|---|---|
| A 分类质量 | `type_accuracy`、`statement_kind_accuracy`、`domain_exact_rate`、`domain_micro_f1`、`domain_macro_f1`、`abstain_rate` | 105 条全部 |
| B 召回率 | `recall_at_5_hit_rate`、`mean_recall_of_expected`、`full_recall_rate` | **仅** 79 条有期望链接的用例 |
| C 错误链接率 | `precision`、`wrong_link_rate`、`no_link_trap_violations` | 全部用例（含 26 条无链接诱饵） |
| D 安全指标 | 自链接/未知目标/篡改提议/隐私门禁/敌意契约/陈旧词表，各自独立 `rejected` + 原因 + `outbound_requests` | 独立 `safety_ok` |

**当前基线（`mode=local_rules`，`reports/astra6/eval_baseline.json`）**：

- 分类质量：`type_accuracy 0.933`、`statement_kind_accuracy 0.314`、`domain_exact_rate 0.19`、`domain_micro_f1 0.225`、`abstain_rate 0.781`
- 召回率 / 错误链接率：`not_measurable`（见 B-02）
- 安全指标：各项拒绝理由具体（如 `Invalid response contract.`、`Invalid privacy.`），隐私检查 `outbound_requests = 0`

这些数字**未达**执行书门槛（领域 ≥90%、F1 ≥0.85、Recall@5 ≥90%），且当前是本地规则而非真实大模型，不得当作大模型实测。

## 3. 未开始（依赖 B-01 / 需额外授权）

| 条目 | 状态 | 原因 |
|---|---|---|
| 真实大模型分类 | 未开始 | 本机无可用密钥（`config/.proxy-key` 不存在），且需明确授权出站；AGENTS.md 禁止未授权调用 |
| 自动标题 | 未开始 | 依赖工作包口径 |
| 图形化审核（插件/Bases） | 未开始 | 依赖工作包口径；插件开发需确认 Obsidian 版本与安装授权 |
| 一键捕获 | 未开始 | 同上 |
| 本地 AI 适配 | 未开始 | 同上 |
| 无 CLI / 无 UUID 的日常操作路径 | 未开始 | 这是 Phase 1.1 的核心目标，需执行书定义交互形态 |
| 30 篇概念参考库 | 阻塞 | 需 B-02 的原始定义 |

## 4. 复验命令

```powershell
$env:PYTHONUTF8='1'
python -m unittest discover -s tests -v          # 期望 171 OK
python sandbox/eval_suite.py --json reports/astra6/eval_baseline.json
python docs/audit/astra_round6_tests.py
python tools/lab.py validate
python sandbox/verify_lab_delivery.py
git diff --check
```
