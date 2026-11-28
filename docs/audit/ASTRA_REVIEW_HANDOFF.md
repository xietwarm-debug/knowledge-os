# ASTRA 复审入口

状态：**待 Astra 独立复审（第五轮）。** 修复由 DeepSeek Harness 完成，未自行宣称 Phase 1 通过。Phase 2 未启动。

**未关闭项**：E01（P1，冲突副本完整性）本轮修复并附哈希证据，**仍待复审确认**。**F11 队列语义仍为部分完成，未关闭**。GUI、真实模型质量、人工时长、鸿蒙、独立介质、掉电耐久仍未验收。手写 YAML 子集等既有边界未因本轮通过而关闭。

## 复审入口（按顺序）

1. `docs/audit/ASTRA_PHASE_1_AUDIT.md` — 第一轮（原样保留）
2. `docs/audit/ASTRA_PHASE_1_REAUDIT.md` — 第二轮（原样保留）
3. `docs/audit/ASTRA_PHASE_1_REAUDIT_ROUND_3.md` — 第三轮（原样保留）
4. `docs/audit/ASTRA_PHASE_1_REAUDIT_ROUND_4.md` — 第四轮（原样保留）
5. `docs/audit/ASTRA_PHASE_1_REAUDIT_ROUND_5.md` — 第五轮（原样保留）
6. `docs/audit/PHASE_1_FIX_ROUND_5.md` — **本轮 E01**（先看这份）
7. `docs/audit/PHASE_1_FIX_ROUND_4.md`、`..._ROUND_3.md`、`..._ROUND_2.md`、`PHASE_1_FIX_REPORT.md` — 历轮
8. `PHASE_1_REVIEW.md` — 阶段评审

独立探针（五套均未改动）：
`astra_boundary_tests.py`（A01–A14）、`astra_recheck_tests.py`（B01–B06）、`astra_round3_tests.py`（C01–C04）、`astra_round4_tests.py`（D01/D02）、`astra_round5_tests.py`（E01）。

## 本轮修改位置

| 文件 | 关注点 |
|---|---|
| `services/vault_core.py` | `BundleIncomplete`；`store_version_blob()`（暂存→校验→发布）；`blob_is_intact()`；`quarantine_blob()`；`verify_bundle_observations()`；`write_conflict_bundle()` 与 `_observe_extra()` 共用完整性规则；`_resolve_journal()` 保全未完成时保留活动事务、计入 `incomplete`；`_recover()` 返回 `incomplete` |
| `tests/test_audit_round5.py` | 15 项 E01 回归 |
| `sandbox/r5_evidence.py` | 12 个故障点的清单哈希证据 |

## 复验命令

```powershell
$env:PYTHONUTF8='1'
cd E:\Work\Knowledge-OS\Knowledge-OS-Codex

python -m unittest discover -s tests -v            # 期望 157 OK，0 跳过
python tools/lab.py validate                       # 期望 passed, unfinished_journals 0, unresolved_conflicts []
python sandbox/verify_lab_delivery.py              # 期望 86 文件, ZIP SHA 相等, 语义通过
python sandbox/verify_research.py                  # 期望 partial（Phase 0 基线）
python docs/audit/astra_boundary_tests.py          # exit 0 = 执行完成
python docs/audit/astra_recheck_tests.py           # exit 0 = 执行完成
python docs/audit/astra_round3_tests.py            # exit 0 = 执行完成
python docs/audit/astra_round4_tests.py            # exit 0 = 执行完成
python docs/audit/astra_round5_tests.py            # exit 0 = 执行完成
python sandbox/r5_evidence.py                      # 本轮逐故障点哈希证据
git diff --check -- . ':(exclude)G02_AI_KNOWLEDGE_DISCOVERY.md'
```

定向复验 E01：

```powershell
python -m unittest tests.test_audit_round5 -v                                  # 15 项
python -m unittest tests.test_audit_round5.E01SingleRunFaultTests -v           # original/intended/current/latest
python -m unittest tests.test_audit_round5.E01BookkeepingOrderTests -v         # 顺序与隔离
python -m unittest tests.test_audit_round5.E01StabilityTests -v                # 三次恢复 / resolve_conflict / D01 / D02
```

## 第五轮探针读数如何解释

| 字段 | 读数 | 解释 |
|---|---|---|
| `declared_complete_but_bad_roles` | `[]` | **E01 关闭**：清单引用的每个副本都通过实际读盘哈希校验 |
| `current_intact` | `true` | 原位置笔记未被改写 |
| `journal_archived` | `true` | 完整保全后才归档，符合「完整后再终结」的要求 |
| `resolve current:` | 不再出现 | `resolve_conflict(..., "current")` 成功取回并校验通过（此前会报 digest 不符） |
| 探针的注入钩子 | **不再触发** | 该钩子挂在最终内容寻址路径的 `write_bytes` 上。修复后该路径由 `staging.replace()` 发布，不存在对它的直接写。读数变好来自**结构改变**，不是拦住异常。等价故障已改为注入**暂存写入**，由 15 项回归与 `r5_evidence.py` 覆盖 |

`quarantined: "VaultError: Note not found."` 出现在多个探针：它们把笔记写成不可解析内容，按 D01 要求原样保留，回执循环因此无法 `find`，如实隔离。属正确行为。

## 需要重点挑战的假设

1. **暂存命名 `versions/.staging-<uuid>.bin`**：中断只会留下暂存文件，不会污染 `<sha>.bin`。请确认没有路径会把暂存文件当成正式副本。
2. **已存在副本的验证成本**：每次恢复都会读回并重算已存在副本的哈希（3–4 个小文件）。请确认这在目标规模下可接受。
3. **`damaged/` 只增不清理**：损坏现场保留作为证据，但没有上限与清理策略。请判断是否需要配额或手工清理流程。
4. **`meta.json` 自身损坏**：若清单不可解析，下次恢复按「无清单」重建观测列表——版本文件仍在，但角色标签可能丢失。未做故障注入验证，列为残余风险。
5. **`incomplete` 的语义**：仅在「保全未完成」或「记账失败」时出现，且事务保持活动。请确认没有把它当作成功的路径。
6. **`_recover` 的上层回执循环**：日志不完整时其回执被跳过（不会绕过日志补发）。请复查 `blocked_receipts` 与 `incomplete` 的组合是否有缝。

## 未关闭与未验证

| 项 | 状态 |
|---|---|
| F11 审核队列语义 | **部分完成**，未关闭 |
| 掉电耐久（fsync） | 未验证；仅证明进程中断可恢复 |
| 真实 Obsidian 并发 | 未验证；本轮为进程内注入 |
| 冲突的人工裁决 | 仅 `resolve_conflict()` 代码入口，无 GUI |
| `damaged/` 清理策略 | 未实现 |
| GUI（Bases/双链/Properties） | 未走查 |
| 真实模型分类质量 | 未调用 |
| 手机 / 鸿蒙 / 独立介质 | 未验证 |
| 人工操作时长 | 未测量 |
| 质量指标（留出集 2.5%） | 未达执行书门槛，Phase 1 验收阻断项 |
| F04 路径替换窗口、F06 手写 YAML、F07 渲染、F08 路径黑名单 | 沿用既有未关闭标注 |

## 关闭依据

| 项 | 级别 | 状态 | 依据 |
|---|---|---|---|
| E01 | P1 | 已修复待复审 | 暂存→校验→发布；已存在副本按内容验证；损坏副本隔离后重建；完整性核对先于清单/终结/归档；`incomplete` 保留活动事务；12 个故障点全部核验 |
| D01 / D02 | P0 | 保持已修复 | 第四轮用例与探针复跑无回退 |
| C02–C04、R1–R6、F01–F12 | — | 保持已修复 | 五套探针复跑无回退 |

最终以 Astra 复审为准。
