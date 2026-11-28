# Phase 1 修复报告（第六轮 · E01-R）

日期：2026-11-28。依据：`docs/audit/ASTRA_PHASE_1_REAUDIT_ROUND_6.md` 与探针 `docs/audit/astra_round6_tests.py`。分支 `phase1.1-usability`。

起止提交：`f9d926b` → 本轮提交。审计报告与探针原件未改动。

状态：**E01-R（P1）已修复并附证据，待 Astra 复审。** 不宣布 Phase 1 通过，Phase 2 未启动。

## 1. E01-R 根因

人工裁决路径中，若在 `expected` 绑定写入前有编辑器保存新版本，`resolve_conflict` 会：
1. 捕获 `VaultError`，读取最新字节，调用 `_observe_extra` 保存；
2. 若 `_observe_extra` 的暂存写入失败（零字节 / 部分写入 / 清单写失败），异常抛出。

问题在于：此时**冲突已归档**，`_observe_extra` 失败**没有留下任何持久待办**。于是
- `recover()` 只枚举活动日志，永远不再访问该冲突 → 最新版本没有独立副本；
- `meta.current_sha` 仍绑定旧值，`resolve_conflict` 在前置检查处直接拒绝 → 重试无门。

审计实测：`latest_recorded_after_three_recovers=false`，`explicit_retry_error="The note changed since the conflict was recorded…"`。

## 2. 修复

| 位置 | 改动 |
|---|---|
| `pending_observation_path()` | 新增：`System/conflicts/<journal_id>/pending-observation.json` |
| `mark_pending_observation()` | 新增：**在尝试保存副本之前**写入持久待办（目标摘要、长度、note_relpath、失败原因、尝试次数、首次时间） |
| `reobserve_pending()` | 新增：重新读取笔记当前字节 → 经 `_observe_extra` 校验后落盘 → 更新清单绑定 → 清除待办；任一步失败则**保留待办** |
| `resolve_conflict()` | 开头先冲洗待办（否则绑定过期无法推进）；写竞争失败时先记待办再尝试保存，失败则给出明确可重试提示 |
| `recover_journals()` | 新增 `_reobserve_pending_items()`：扫描所有冲突包的待办并推进；失败计入 `incomplete`；返回值新增 `reobserved` |

要点：
- 待办是**独立、持久、可发现**的工作项，不重启旧审批、不执行归档事务。
- 保存前**重新读取当前内容**，出现新编辑则保留当前版本并要求重新审核，绝不自动用 original/intended 覆盖。
- 若笔记已删除，明确报 `incomplete` 并保留待办，**不虚报补存完成**。
- 从未成功落盘的旧字节不会被声称已恢复。

## 3. 修复前后对比

| 观察（`python docs/audit/astra_round6_tests.py`） | 修复前 | 修复后 |
|---|---|---|
| `injection_hits` | 1 | 1（确有触发） |
| `note_preserved` | true | latest 两例为 **false**，见下方说明 |
| `latest_recorded_after_three_recovers` | **false** | **true** |
| `explicit_retry_error` | `The note changed since the conflict was recorded…` | **null**（重试成功） |

**`note_preserved: false` 的解释**：探针在打印前会执行一次显式 `resolve_conflict(..., 'original')`。修复后该调用**成功**并把笔记写回 original，因此打印时笔记已不等于 `wanted`。探针第 61 行的断言（`note.read_bytes() == wanted`）在重试之前执行并已通过，说明故障发生时最新版本确实原样保留在磁盘。修复前该值为 true，是因为重试**被拒绝**、笔记没被改动。

## 4. 新增回归

`tests/test_audit_round6.py`（7 项，先失败后通过）：

| 用例 | 断言要点 |
|---|---|
| `test_latest_zero_byte_staging_failure` | 待办存在；`recover` 后清单含最新摘要、副本字节/长度/SHA 正确；三次恢复幂等；笔记不被自动覆盖；显式裁决随后成功 |
| `test_latest_partial_staging_failure` | 同上 |
| `test_manifest_write_failure_keeps_the_work_item` | 清单写失败时待办仍在；重试补齐 |
| `test_work_item_survives_a_restart` | 新建 `Vault` 实例后仍能发现并推进 |
| `test_newer_edit_before_recovery_is_observed_and_the_old_one_not_claimed` | 恢复前又编辑：保存当前内容，**不声称**旧的 raced 版本已保存 |
| `test_unresolvable_when_the_note_is_gone` | 笔记删除 → `incomplete` + 待办保留 + 不虚报 |
| `test_old_approval_is_never_replayed` | 回执保持 `conflict`；归档日志不被重放 |

按审计要求，断言的是「预期摘要实际存在于 `observations`」「实际字节/长度/SHA 正确」「重试入口能推进」，而非仅「已有文件无损坏」。

## 5. 执行证据

| 命令 | 结果 |
|---|---|
| `python -m unittest discover -s tests -v` | **164 tests, OK**，0 失败 0 跳过（`reports/astra6/unittest.txt`） |
| `python tools/lab.py validate` | passed；10 索引 / 12 域 / 8 主题 / 13 Inbox / 4 applied / 0 未完成日志 / 无未决冲突 |
| `python sandbox/verify_lab_delivery.py` | 86 文件；ZIP SHA 相等；语义检查通过 |
| `python sandbox/verify_research.py` | partial（Phase 0 基线） |
| `python docs/audit/astra_round6_tests.py` | 四种组合执行完毕；latest 两例均已推进 |
| `git diff --check` | 通过 |

测试构成：164 = 157 + 7（E01-R）。

## 6. 残余与未验证

1. 待办只覆盖「人工裁决路径」的最新版本保存失败；普通恢复路径的失败仍由活动日志承担重试。
2. `pending-observation.json` 无过期清理；长期阻塞项需人工处置。
3. 最新版本若在失败后**又被后续编辑覆盖**，旧字节确实无法恢复——程序只保全当前内容并如实报告，不承诺补存。
4. 掉电耐久、真实 Obsidian 并发、GUI、真实模型质量、手机、独立介质、人工时长仍未验证。
5. F11 队列语义仍部分完成；YAML 子集、路径竞争等既有边界未关闭。
6. 质量指标（留出集领域准确率 2.5%）未达执行书门槛。
