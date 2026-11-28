# Phase 1 修复报告（第四轮）

日期：2026-11-28。依据：`docs/audit/ASTRA_PHASE_1_REAUDIT_ROUND_4.md` 与独立探针 `docs/audit/astra_round4_tests.py`。

起止提交：`6cce2b9` → 本轮提交（见 §9）。四份审计报告与四套独立探针**原样保留，未改动**。

状态：**D01（P0）、D02（P0）与冲突包重跑问题已修复并附字节级证据。F11 仍为部分完成。待 Astra 独立复审，Phase 2 未启动。** 不自行宣布 Phase 1 通过。

## 1. 修改位置

| 文件 | 改动 |
|---|---|
| `services/vault_core.py` `_resolve_journal` | **删除**空文件/前缀启发式分支；任何既非 original 也非 intended 的当前内容一律进入冲突 |
| `services/vault_core.py` `write_conflict_bundle` | 改为按 SHA-256 追加存储 `versions/<sha>.bin`；`meta.json` 带只增不减的 `observations` 列表，最后写入 |
| `services/vault_core.py` `resolve_conflict` | **新增**显式人工裁决入口：按名称选择要恢复的版本，写入绑定 `expected=刚读取的字节` |
| `services/vault_core.py` `_observe_extra` | **新增**修复过程中再次被编辑时，把最新版本也追加进冲突包 |
| `services/vault_core.py` `_resolve_journal` 终结分支 | 已处于 `conflict` 的事务继续吸收新观察版本，不重放、不发布 |
| `tools/lab.py validate` | 增加 `unresolved_conflicts`，让未决冲突可见 |
| `tests/test_audit_round4.py` | **新增** 14 项 D01/D02/D03/幂等/正面对照回归 |
| `tests/test_audit_round2.py`、`tests/test_audit_round3.py` | 按审计要求调整旧半写断言：不再要求自动覆盖回原文件 |
| `sandbox/r4_evidence.py`、`sandbox/r3_evidence.py` | 证据脚本 |

## 2. D01 / P0 · 前缀被误判为程序半写

**根因**：`_resolve_journal` 把 `raw == b''` 或 `journal['new'].startswith(raw)` 当作「我们自己的中断写」，直接 `atomic_write(note_path, journal['original'])` 覆盖。字节前缀只描述**内容形状**，无法证明**是谁写的**；用户删短正文后恰好形成目标版本的前缀，就会被自动改写回去。

**修复**：删除该分支。分类只剩三种：

| 当前字节 | 判定 | 动作 |
|---|---|---|
| == intended | 写入已落盘 | 仅补记账 |
| == original | 尚未生效 | 重新过完整审批门禁 |
| **其他（含空文件、任意前缀、任意第三版本）** | **未知版本** | **不写笔记**，保全全部版本，事件置 `conflict` |

**修复前**（审计探针，基线 `6cce2b9`）：
```
prefix {"edit_preserved": false, "conflict_snapshots": 0, "recovered_from_journal": 1}
```
**修复后**：
```
prefix {"edit_preserved": true, "conflict_snapshots": 0, "conflicts": 1, "recovered_from_journal": 0}
```

**字节证据**（`reports/astra4/r4_evidence.txt`，`D01 prefix of intended`）：磁盘保留用户版本 369 字节（`fe4a9580…`），冲突包含三个版本：

| 角色 | SHA-256（前 16） | 字节 |
|---|---|---|
| intended | `57a0b5bd892d7bb4` | 373 |
| original | `71d40b116c699293` | 279 |
| current（用户） | `fe4a95801aa25b70` | 369 |

清空案例（`D01 emptied file`）：文件**仍为空**（`still_empty: true`），冲突包含 0 字节版本 `e3b0c44298fc1c14`、original 279 字节、intended 373 字节，全部可逐字节取回。

## 3. D02 / P0 · 恢复写入没有版本保护

**根因**：冲突/半写分支调用 `atomic_write(note_path, journal['original'])` 时**没有传 `expected`**，于是走无条件替换分支，绕过了锁内版本比较；检查之后编辑器保存的新版本会被覆盖。

**修复**：
1. 冲突路径**完全不写笔记**（D01 修复的结果），因此不存在可被覆盖的窗口。
2. 所有仍然会写笔记的恢复路径都绑定 `expected`：
   - 重新发布走 `apply_receipt` → `apply_transaction` → `atomic_write(note['path'], new_data, note['bytes'])`；
   - 显式修复 `resolve_conflict` → `atomic_write(note_path, data, expected=current)`。
3. 写入临界区检测到变化时**停止写入、保留最新文件**，并把最新版本追加进冲突包后报错。

**审计探针 `recovery_race` 的读数说明（重要）**：该探针通过在「我们的笔记写入」被调用时顺带写入 `edited` 来模拟编辑器保存。修复后冲突路径**不再写笔记**，钩子从不触发，因此探针最后读到的是它自己先写下的半写字节，输出 `edit_preserved: false`。

这是**探针测量方式**造成的，不是内容被覆盖。提供三项独立证据：

| 证据 | 内容 |
|---|---|
| `r4_evidence.txt` `D02 recovery race (probe mirror)` | `note_write_attempted: false`，磁盘字节 == 探针自己写入的 `new[:8]`，冲突包含该 8 字节版本 + original + intended |
| `test_D02_conflict_path_never_writes_the_note` | 让「编辑器」先落盘再让恢复继续 → 编辑器字节完整保留 |
| `test_D02_gate_replay_is_also_bound_to_the_checked_version` | 重新发布门禁路径同样被 `expected` 保护：编辑器抢到先手时保存不被覆盖 |
| `test_D02_explicit_repair_binds_expected_and_refuses_a_newer_edit` | 显式修复期间再编辑 → 修复中止，最新版本保留并已进入冲突包 |

显式修复再编辑的实测输出：
```
"D02 editor save during explicit repair":
  repair_refused: "VaultError: The note was edited again during repair; the newest version was kept and preserved in the conflict bundle."
  newest_edit_kept: true
  versions: 4 个（最新 34 字节、被替换的 14 字节、original 279、intended 373）
```

**注意**：本轮未把工具内部锁当作 Obsidian 参与锁定的证据。上述均为**进程内函数边界注入 + 真实 `atomic_write` 版本比较**，不是 GUI 并发实测。

## 4. 冲突包重跑覆盖问题

**根因**：`write_conflict_bundle` 在同一 `journal_id` 目录下直接 `write_bytes(current.bin)`。若冲突包已保存、事件尚未终结就中断，用户再次编辑后再恢复，会**覆盖前一次的 `current.bin`**，「保全三版本」的承诺在重跑中失效。

**修复**：所有版本按内容哈希存为 `versions/<sha256>.bin`，只增不改；`meta.json` 维护只增不减的 `observations`（角色 + SHA + 字节数），最后写入作为「套件完整」标记；事件状态在这之后才更新。

**重跑实测**（`D03 conflict bundle rerun`）：

| 阶段 | 保留下来的版本 |
|---|---|
| 第一次恢复后 | intended 373、original 279、user-one 16 |
| 中断后再次编辑并恢复 | intended 373、original 279、**user-one 16**、**user-two 35** |

`first_still_present: true`、`second_present: true`、`original_present: true`、`intended_present: true`、`on_disk_is_second: true`。`meta.observations` 中 `current` 出现两条记录（`fb832c99…` 16 字节、`b42f1882…` 35 字节），证明是追加而非覆盖。

## 5. 连续三次恢复

`Three recoveries`：磁盘字节 SHA、版本集合、回执状态三者在 run1/run2/run3 完全一致（`business_stable_2: true`、`business_stable_3: true`）。回执始终为 `approve_selected:conflict`，未被重放为成功。

首轮与后续的 `conflicts` 计数不同（1 → 0 → 0）属**首次执行的工作量**，业务状态未变；测试 `test_three_recovers_keep_state_and_preserved_versions` 比较的是业务状态。

## 6. 恢复入口其余写入的一致性

| 入口 | 是否绑定 `expected` | 说明 |
|---|---|---|
| 冲突路径 | 不写笔记 | 无覆盖窗口 |
| 重新发布（门禁） | 是 | `apply_transaction` 传 `note['bytes']`，`atomic_write` 在锁内再比较 |
| 显式修复 `resolve_conflict` | 是 | `expected=刚读取的 current` |
| relink | 是 | `_apply_relink_bytes` 传 `journal['original']` |
| 补记账（`_mark_receipt_*`） | 不涉及笔记 | 只写回执/冲突包 |

## 7. 正面对照与未回退项

| 对照 | 结果 |
|---|---|
| 当前 == original | 走门禁正常发布，`reapplied: 1`，`ai_status: approved` |
| 当前 == intended | 仅补记账，`completed: 1`，活动日志清空 |
| C02 失效重放 | 仍被拒（round3 探针 `status: pending`，`links: null`，`skipped_terminal: 1`） |
| C03 归档隔离 | 仍生效（归档目录 + 终结状态闸门） |
| C04 人工分类保护 | 仍生效（`domains` 被改时撤销明确拒绝） |
| round2 B03/B04/B05 | 无回退 |

**round2 B06 读数变化（有意）**：该探针注入的 `data[:8]` 半写现在被判为未知版本 → `conflicts: 1`、`recovered_from_journal: 0`，而不再是自动还原。这正是本轮 D01 的要求。

## 8. 测试与执行证据

| 命令 | 结果 | 证据 |
|---|---|---|
| `python -m unittest discover -s tests -v` | **142 tests, OK**，0 失败，0 跳过 | `reports/astra4/unittest.txt` |
| `python tools/lab.py validate` | passed；10 索引 / 12 域 / 8 主题 / Inbox 13 / 未注册 0 / 回执 4 applied / 未完成日志 0 / **未决冲突 []** | `reports/astra4/validate.txt` |
| `python sandbox/verify_lab_delivery.py` | 86 文件；ZIP SHA-256 相等；语义检查原库与副本均通过 | `reports/astra4/delivery.txt` |
| `python sandbox/verify_research.py` | partial（Phase 0 基线 24/26） | `reports/astra4/research.txt` |
| `python docs/audit/astra_boundary_tests.py` | exit 0 | `reports/astra4/probe_round1.txt` |
| `python docs/audit/astra_recheck_tests.py` | exit 0 | `reports/astra4/probe_round2.txt` |
| `python docs/audit/astra_round3_tests.py` | exit 0 | `reports/astra4/probe_round3.txt` |
| `python docs/audit/astra_round4_tests.py` | exit 0 | `reports/astra4/probe_round4.txt` |
| `git diff --check` | exit 0（排除用户原稿 G02） | — |

测试构成：142 = 62（F01–F12）+ 13（R1–R6）+ 24（C01–C04）+ 14（D01/D02/D03）+ 29（加强/补充）。

## 9. 提交范围

提交 `（见 Git 日志：本轮提交）`，起 `6cce2b9`。

- 修改：`services/vault_core.py`、`tools/lab.py`、`tests/test_audit_round2.py`、`tests/test_audit_round3.py`、`sandbox/r3_evidence.py`
- 新增：`tests/test_audit_round4.py`、`sandbox/r4_evidence.py`、本报告、`docs/audit/ASTRA_REVIEW_HANDOFF.md` 更新
- 纳入版本控制（**内容未改**）：`docs/audit/ASTRA_PHASE_1_REAUDIT_ROUND_4.md`、`docs/audit/astra_round4_tests.py`
- 未修改：第一至第三轮的审计报告与三套探针
- 交付库 `Knowledge-OS-Lab/` 与 `vault-lab-template/` 内容未变（`git status` 干净）；未推送远端

## 10. 残余风险与未验证项

1. **冲突需要人工裁决**：冲突包不会自动合并。`resolve_conflict(journal_id, choice)` 是显式入口，目前无 GUI，只有代码/CLI 级调用；`validate` 会列出未决冲突目录。
2. **`resolve_conflict` 的 `current` 选项**会写回最后观察到的版本，用于用户确认「就以现状为准」；该路径同样绑定 `expected`。
3. **掉电耐久未验证**：仅 `flush()`，无 `fsync`；日志、冲突包与笔记同卷，卷损坏时同失。本轮证明的是**进程中断**可恢复。
4. **不是 GUI/真实编辑器并发测试**：所有注入均为进程内函数边界，未证明 Obsidian 与工具之间的真实并发行为。
5. **C03 探针仍以 `VaultError: Note not found.` 结束**：探针主动写入 `b'broken'` 后，按「保留未知内容」要求原样保留，探针自身 `find()` 无法解析。这是正确行为的结果，幂等性以 `Three recoveries` 与 `test_C03_*` 为准。
6. **F11 部分完成**：「待审核」「未处理」视图仍均筛 `pending`，未区分「未生成建议 / 已生成建议 / deferred」。
7. **F04 路径替换窗口、F06 YAML 子集、F07 渲染、F08 路径黑名单**：沿用既有未关闭标注。
8. **未执行**：GUI（Bases/双链/Properties）、真实模型分类质量、手机/鸿蒙、独立介质恢复、人工操作时长。
9. **质量指标**：Phase 1 留出集领域准确率 2.5%，未达执行书门槛，仍是验收阻断项。
