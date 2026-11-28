# Phase 1 修复报告（第五轮）

日期：2026-11-28。依据：`docs/audit/ASTRA_PHASE_1_REAUDIT_ROUND_5.md` 与独立探针 `docs/audit/astra_round5_tests.py`。

起止提交：`a8079bf` → `89c4505`。五份审计报告与五套独立探针**原样保留，未改动**。

状态：**E01（P1，冲突副本完整性）已修复并附哈希证据。D01/D02 未回退。F11 仍为部分完成。待 Astra 独立复审，Phase 2 未启动。** 不自行宣布 Phase 1 通过。

## 1. 修改范围

| 文件 | 位置与改动 |
|---|---|
| `services/vault_core.py` | 新增 `BundleIncomplete(VaultError)`、`store_version_blob()`、`blob_is_intact()`、`quarantine_blob()`、`verify_bundle_observations()`；`write_conflict_bundle()` 与 `_observe_extra()` 改为共用同一完整性规则；`_resolve_journal()` 在保全未完成时保留活动事务并计入 `incomplete`；`_recover()` 返回值新增 `incomplete` |
| `tests/test_audit_round5.py` | **新增** 15 项 E01 回归 |
| `sandbox/r5_evidence.py` | **新增** 逐故障点哈希证据脚本 |
| `tools/lab.py` | 未改（`validate` 已有 `unfinished_journals` / `unresolved_conflicts` 可暴露未完成状态） |

## 2. E01 根因

`write_conflict_bundle` 与 `_observe_extra` 都以 `blob.exists()` 判断版本副本是否已保存：

```python
blob = versions / f'{digest}.bin'
if not blob.exists():
    blob.write_bytes(data)          # 直接写最终内容寻址路径
```

而 `blob.write_bytes` 若被中断，会在**最终路径**上留下同名但内容不完整的文件。重跑时 `exists()` 为真，于是**跳过写入、也不校验哈希**，随即写出 `meta.json`、把事件置 `conflict`、归档日志。结果是：清单宣称三个版本都已保全，实际其中一个是被截断的副本，`resolve_conflict` 取回时才发现摘要不符。

**修复前探针输出（基线 `a8079bf`）**：
```
{"current_intact": true,
 "declared_complete_but_bad_roles": ["current"],
 "journal_archived": true, ...}
resolve current: The recorded version file does not match its digest.
```

## 3. 修复要点

1. **暂存 → 校验 → 发布**：副本先写入 `versions/.staging-<uuid>.bin`，读回后核对字节数与 SHA-256，通过后才 `os.replace` 到 `versions/<sha>.bin`。写入期间中断只会留下暂存文件，不会污染内容寻址路径。
2. **已存在的副本同样验证**：`blob_is_intact()` 实际读盘重算长度与摘要；不符则把损坏副本移入 `damaged/<sha>.<rand>.bin` 作为现场保留，再用可信输入重新生成。
3. **两个入口共用同一规则**：`write_conflict_bundle` 与 `_observe_extra` 都调用 `store_version_blob()`。
4. **宣告完整前核对全部引用**：`verify_bundle_observations()` 逐项校验，任一项不符即抛 `BundleIncomplete`，**不写 `meta.json`**。
5. **失败可重试、不误报、不归档**：`_resolve_journal` 捕获 `BundleIncomplete` 与记账阶段的 `OSError`，计入 `report['incomplete']` 并**保留活动事务**；不置 `conflict`、不归档。顶层 `recover()` 返回值新增 `incomplete` 列表。
6. **单项损坏不阻断其他事务**：逐日志独立处理（`recover_journals` 的 per-item try）。
7. **不覆盖笔记、不删除有效版本、不放宽冲突保护**：D01/D02 路径未改动。

## 4. 修复后探针与各故障点结果

**第五轮探针（修复后）**：
```
{"current_intact": true,
 "declared_complete_but_bad_roles": [],
 "journal_archived": true,
 "result": {..., "incomplete": [], "conflicts": 0, ...}}
```
`resolve current:` 一行不再出现，说明 `resolve_conflict(..., "current")` 成功取回并校验通过。

**关于该探针的注入点（必须说明）**：探针把 `Path.write_bytes` 钩在 `stem == sha(user)` 的 `.bin` 上，即**最终内容寻址路径**。修复后该路径由 `staging.replace()` 发布，不再有任何 `write_bytes` 直接写它，因此钩子**不会触发**（`sandbox/r5_evidence.py` 的 `injection_fired: false` 明确记录这一点）。即：该探针的注入点在修复后已不存在，读数变好是**结构改变**的结果，不是「拦住异常」。

等价的故障因此改用**注入到新的暂存写入**来验证，见下表。

| 故障注入点 | 修复后结果（`reports/astra5/r5_evidence.txt`） |
|---|---|
| original 零字节 / 部分写入 | 活动日志保留、回执仍 `pending`、`incomplete` 有记录；重试后完成，三份副本 `verified: true` |
| intended 零字节 / 部分写入 | 同上 |
| current 零字节 / 部分写入 | 同上 |
| latest（`_observe_extra`）部分写入 | 修复被拒 `BundleIncomplete`；**清单未宣告**损坏副本（`damaged_roles: []`）；最新字节仍在磁盘 |
| 同名副本已存在但内容不符 | 旧副本移入 `damaged/`（保留 1 个现场文件），用真实字节重新生成，`regenerated_matches_user: true` |
| 副本完成、`meta.json` 未写 | 事件未终结（回执 `pending`）、日志仍活动、无 `meta.json`；重试完成 |
| `meta.json` 完成、事件未终结 | 回执 `pending`、日志仍活动、`incomplete` 有记录；重试完成并置 `conflict` |
| 一个损坏事务 + 一个健康事务 | 损坏项 `journal_active: true`、健康项 `journal_active: false`；重试后两者均 `damaged_roles: []` |
| 连续三次恢复 | `stable: true`，笔记 SHA 与三份副本声明值完全不变 |

## 5. 哈希验证

每个案例都从 `meta.json` 取回声明值，再**实际读盘重算**：

| 字段 | 含义 |
|---|---|
| `declared_sha` / `declared_bytes` | 清单声明的摘要与长度 |
| `actual_sha` / `actual_bytes` | 现场重算结果 |
| `verified` | 两者一致才为 `true` |
| `damaged_roles` | 所有不符项，修复后全部为 `[]` |

抽查（`Audit probe equivalent`）：
```
original   declared 4a45a602… verified true
intended   declared 8f2c…    verified true
current    declared …        verified true
damaged_roles: []
```
预置损坏副本案例另记录 `quarantined_damaged: 1`，证明损坏现场被保留而非静默丢弃。

## 6. 测试与执行证据

| 命令 | 结果 | 证据 |
|---|---|---|
| `python -m unittest discover -s tests -v` | **157 tests, OK**，0 失败，0 跳过 | `reports/astra5/unittest.txt` |
| `python tools/lab.py validate` | passed；10 索引 / 12 域 / 8 主题 / Inbox 13 / 未注册 0 / 回执 4 applied / 未完成日志 0 / 未决冲突 [] | `reports/astra5/validate.txt` |
| `python sandbox/verify_lab_delivery.py` | 86 文件；ZIP SHA-256 相等；语义检查原库与副本均通过 | `reports/astra5/delivery.txt` |
| `python sandbox/verify_research.py` | partial（Phase 0 基线 24/26） | `reports/astra5/research.txt` |
| `python docs/audit/astra_boundary_tests.py` | exit 0 | `probe_round1.txt` |
| `python docs/audit/astra_recheck_tests.py` | exit 0 | `probe_round2.txt` |
| `python docs/audit/astra_round3_tests.py` | exit 0 | `probe_round3.txt` |
| `python docs/audit/astra_round4_tests.py` | exit 0 | `probe_round4.txt` |
| `python docs/audit/astra_round5_tests.py` | exit 0 | `probe_round5.txt` |
| `python sandbox/r5_evidence.py` | 12 个案例全部符合预期 | `r5_evidence.txt` |
| `git diff --check` | exit 0（排除用户原稿 G02） | — |

测试构成：157 = 62（F01–F12）+ 13（R1–R6）+ 24（C01–C04）+ 14（D01/D02/D03）+ 15（E01）+ 29（加强/补充）。

## 7. 未回退确认与探针逐条解释

| 探针 | 读数 | 是否符合预期 |
|---|---|---|
| 第一轮 A01–A14 | 与历轮一致（A08 仍为探针注入点失效说明） | 是，无回退 |
| 第二轮 B01–B06 | B03 `journals_reapplied: 1`；B06 `conflicts: 1`（D01 语义）；B04/B05 拒绝 | 是，无回退 |
| 第三轮 C01–C04 | C01 `edit_preserved: true`、`conflicts: 1`；C02 `pending` 且无链接；C03 探针因主动写入 `broken` 而在 `find` 处报错（内容被保留的正确结果）；C04 明确拒绝 | 是 |
| 第四轮 prefix | `edit_preserved: true`、`conflicts: 1` | 是，D01 未回退 |
| 第四轮 recovery_race | `edit_preserved: false` | 探针测量边界：冲突路径不写笔记，其模拟保存不被触发；由 `test_D02_*` 与 `test_audit_round5` 的 D02 用例覆盖 |
| 第五轮 | `declared_complete_but_bad_roles: []` | 是，E01 关闭；注入点已移除 |

`quarantined: "VaultError: Note not found."` 出现在多个探针中：这些探针把笔记写成不可解析内容，按 D01 要求原样保留，回执循环因此无法 `find` 到该笔记并如实隔离。属正确行为，非缺陷。

## 8. 提交范围

提交 `89c4505`，起 `a8079bf`。

- 修改：`services/vault_core.py`
- 新增：`tests/test_audit_round5.py`、`sandbox/r5_evidence.py`、本报告、`docs/audit/ASTRA_REVIEW_HANDOFF.md` 更新
- 纳入版本控制（**内容未改**）：`docs/audit/ASTRA_PHASE_1_REAUDIT_ROUND_5.md`、`docs/audit/astra_round5_tests.py`
- 未修改：第一至第四轮审计报告与四套探针
- `Knowledge-OS-Lab/` 与 `vault-lab-template/` 内容未变；未推送远端

## 9. 残余风险与未验证事项

1. **`os.replace` 的原子性依赖文件系统**：NTFS 上同卷替换是原子的，但未做掉电耐久验证（仅 `flush()`，无 `fsync`）。本轮证明的是**进程中断**可恢复，不是掉电安全。
2. **`damaged/` 目录会累积**：损坏现场被保留而不自动清理，需要人工处置或后续清理策略。目前无上限。
3. **未验证的旧副本来源**：若 `versions/<sha>.bin` 被外部篡改为**恰好等于**声明的长度与摘要（即真实完整内容），程序会接受——这是内容寻址的正常语义。
4. **`meta.json` 自身无冗余**：`meta.json` 用 `atomic_write` 写；若它在写入中损坏，下次恢复会以「清单不可解析」重建观测列表（可能丢失历史角色标签但保留全部版本文件）。未做故障注入验证。
5. **进程异常注入 ≠ 掉电测试**：所有注入都是进程内函数边界或 `atomic_write` 层，未做真实断电、未做真实 Obsidian 并发。
6. **未执行**：GUI（Bases/双链/Properties）、真实模型分类质量、手机/鸿蒙、独立介质恢复、人工操作时长。
7. **F11 部分完成**：「待审核」「未处理」视图仍均筛 `pending`，未完成审核队列语义。
8. **F04 路径替换窗口、F06 手写 YAML 子集、F07 渲染、F08 路径黑名单**：沿用既有未关闭标注。
9. **质量指标**：Phase 1 留出集领域准确率 2.5%，未达执行书门槛，仍是验收阻断项。
