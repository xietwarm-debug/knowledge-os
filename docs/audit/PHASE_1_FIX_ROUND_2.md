# Phase 1 修复报告（第二轮）

日期：2026-11-28。依据：`docs/audit/ASTRA_PHASE_1_REAUDIT.md`（基线 `a39a74d`）与独立探针 `docs/audit/astra_recheck_tests.py`。两份复审材料与两轮探针均**原样保留，未改动**。

起止提交：`a39a74d` → 本轮提交（见 Git 日志）。

状态：**R1–R6 已修复并附回归证据，待 Astra 独立复审。** 未自行宣布 Phase 1 验收通过。Phase 2 未启动。F11 保留为**部分完成**。

## 1. 逐项根因与修改位置

### R1 / P0 · 原地覆盖写入中断导致正文无法恢复

**根因**：上一轮用「锁内原地写」换取窗口安全，代价是失去旧版本的原子保留。写入被截断/半写后，`recover` 只能解析损坏文件并 quarantine（`Unclosed frontmatter`），正文不可恢复。

**修改**：引入**预写日志（write-ahead journal）**。每次笔记事务先把「原始字节」和「目标字节」一起持久化到 `System/journal/<receipt_id>.json`，再做锁内写入，然后标记回执，最后删除日志。恢复只读日志字节，**从不解析笔记**。

| 位置 | 改动 |
|---|---|
| `vault_core.py` `Journal` / `write_journal` | 新增日志结构（含 `original_b64`、`new_b64`、双 SHA-256） |
| `vault_core.py` `Vault.apply_transaction` | journal → 写笔记 → 标记回执 → 删 journal |
| `vault_core.py` `Vault.recover_journals` | 按 SHA 判定三种状态：已完成 / 未写入 / 半写，半写时用日志还原原始字节 |
| `vault_core.py` `_recover` | 先处理 journal，再处理回执；返回 `journals_completed` / `journals_reapplied` / `recovered_from_journal` |

**修复前失败证据**（`docs/audit/astra_recheck_tests.py` B06，基线）：

```
B06 partial write recovery {"quarantined":[{"file":"...json","reason":"VaultError: Unclosed frontmatter."}]}
```

**修复后**：`{"recovered_from_journal": 1}`。

**字节级证据**（`sandbox/r1_evidence.py` → `reports/astra2/r1_evidence.txt`）：

| 中断方式 | 修复前字节 | 损坏后 | 恢复后 | SHA-256 一致 |
|---|---|---|---|---|
| 半写 `data[:8]` | 287 | 8 | 287 | **是**（`271c0fe7…`） |
| 截断为 0 | 287 | 0 | 287 | **是**（`b0cf995f…`） |
| 写后抛异常 | 287 | 381（新版本已落盘） | 381 | 完成为已批准版本，`journals_completed=1` |

### R2 / P1 · 撤销写入后、回执更新前崩溃无法对账

**根因**：撤销先写笔记再更新回执，中间崩溃时笔记已撤销但回执仍 pending；`recover` 因 `review_ref` 已被移除而无法重入，判为 `stale`。

**修改**：撤销改用同一 `apply_transaction`，先落日志。恢复依据日志字节判定「已生效未记账」，补记账而不重做。

**修复前**：`{"marked_stale": 1}`（笔记已撤销，事件被判失效）。
**修复后**：`{"journals_reapplied": 1}`，二次 `recover` 无变化（幂等）。

四个边界均有独立断言：`test_R2_revoke_every_boundary_reconciles` 分别在 `receipt` / `journal` / `note` / `mark` 注入 `OSError`，逐一验证恢复结果与幂等。

### R3 / P1 · 普通 Inbox 笔记阻断其他笔记

**根因**：`_index_by_id` 在「跳过未注册」判断**之前**就解析每个文件；无 frontmatter / 空文件 / 模板文件抛出 `Expected UTF-8 Markdown frontmatter`，使整次索引失败。

**修改**：索引对解析失败的文件归类为**未注册原生笔记**，记录到 `self._unregistered` 并继续；新增 `Vault.pending_registrations()` 暴露明确队列；`register` 处理后自动出队。

**修复前**：`B01 → VaultError: Expected UTF-8 Markdown frontmatter.`
**修复后**：`B01 → null`（正常笔记的 propose/approve 继续工作）。

回归：`test_R3_unregistered_files_do_not_block_registered_notes`（同时存在无 frontmatter、空文件、模板文件）、`test_R3_register_drains_the_queue`。

### R4 / P1 · 候选改名后生成悬空链接

**根因**：`related` 渲染为 `[[<uuid>|<title>]]`，但 Obsidian 按文件名/路径解析，文内 `id` 属性不是链接目标；候选改名后链接指向不存在的名字。

**修改**：新增 `link_for(target_id)` 按目标**当前 Vault 相对路径**生成链接；`resolve_link(link)` 解析（兼容遗留 UUID 形式）；`relink()` 从回执中的不可变 `target_id` 重建所有已发布链接；UUID 权威身份保留在回执。

**修复前**：`B02 → [[272b8da7-…|现金流]]`，目标文件已是 `Readable.md`。
**修复后**：`B02 → [[Notes/Readable|现金流]]`，`resolve_link` 指向 `Notes/Readable.md`。

演示（交付库，`sandbox/demo_e2e.py`）：批准后 `[[Notes/272b…|现金流]]` → 目标改名 `现金流 概念卡.md` → `relink` → `[[Notes/现金流 概念卡|现金流]]`，解析正确。

回归：`test_R4_renamed_candidate_produces_resolvable_link`、`test_R4_relink_repairs_existing_links_after_move`。

### R5 / P1 · 审批/恢复未核对当前词表内容摘要

**根因**：审批只比较 `vocab_version`，同版本号但内容变化可放行；`registry` 为构造时缓存。

**修改**：新增 `vocab_digests()`（同时计算**缓存**与**磁盘**词表摘要）、`check_vocab(expected)`；`_approve` 与 `apply_receipt` 均调用，任一不符即拒绝。

**修复前**：`B05 → 3b9591d9-…`（批准成功）。
**修复后**：`B05 → VaultError: Vocabulary content changed since the proposal; review it again.`

回归：`test_R5_cached_vocab_change_blocks_approval`（改缓存）、`test_R5_disk_vocab_change_same_version_blocks_approval`（改磁盘、版本号不变）、`test_R5_changed_vocab_also_blocks_recovery`。

### R6 / P1 · 非字符串枚举触发 TypeError

**根因**：`merge_remote` 先做 `actual['type'] not in TYPES` 集合成员判断；当 `type` 为 list/dict 时抛 `TypeError: unhashable type`，未被降级路径捕获。

**修改**：先校验 `type` / `statement_kind` / `verification` 为字符串，再做枚举判断；`domain_ids` / `approved_topic_ids` 元素类型分别校验。

**修复前**：`B04 → TypeError: unhashable type: 'list'`
**修复后**：`B04 → VaultError: Remote answer "type" must be a string, got list; local proposal kept.`

回归：`test_R6_non_string_enum_values_raise_vault_error`（list/dict/null/number/float）、`test_R6_full_propose_degrades_safely_for_hostile_types`（完整 propose 流程降级、记录原因、保留本地建议、`model_id=local-controlled-rules-v1`）。

## 2. 测试与文件一致性证据

| 命令 | 结果 | 证据 |
|---|---|---|
| `python -m unittest discover -s tests -v` | **103 tests, OK**，0 失败，0 跳过 | `reports/astra2/unittest.txt` |
| `python tools/lab.py validate` | passed；10 索引 / 12 域 / 8 主题 / 0 插件 / Inbox 13 / 未注册 0 / 待注册 [] / 回执 4 applied / 未完成日志 0 | `reports/astra2/validate.txt` |
| `python sandbox/verify_lab_delivery.py` | 86 文件；ZIP 恢复 SHA-256 相等；语义检查（含**链接可解析**）原库与恢复副本均通过 | `reports/astra2/delivery.txt` |
| `python sandbox/verify_research.py` | partial（Phase 0 字面基线 24/26，非 Phase 1 质量证据） | `reports/astra2/research.txt` |
| `python docs/audit/astra_boundary_tests.py` | exit 0（执行完成） | `reports/astra2/probe_round1.txt` |
| `python docs/audit/astra_recheck_tests.py` | exit 0（执行完成） | `reports/astra2/probe_round2.txt` |
| `git diff --check` | exit 0（排除用户原稿 G02） | `reports/astra2/diffcheck.txt` |

测试新增 13 项 R1–R6 回归（`tests/test_audit_round2.py`）。原有测试数量仅作基线，不替代需求验收。

## 3. 探针观察逐条解释

**第二轮 B01–B06（修复后）**

| 探针 | 观察 | 解释 |
|---|---|---|
| B01 | `null` | 无格式原生笔记不再阻断已注册笔记的 propose |
| B02 | `[[Notes/Readable\|现金流]]` | 链接使用真实路径，可解析；UUID 留在回执 |
| B03 | `journals_reapplied: 1` | 撤销写入已完成但未记账，恢复补记账 |
| B04 | `VaultError: … must be a string, got list` | 类型先于枚举校验，异常进入降级路径 |
| B05 | `VaultError: Vocabulary content changed…` | 同版本号但内容变化被拒绝 |
| B06 | `recovered_from_journal: 1` | 半写恢复原始正文 |

**第一轮 A01–A14（复跑）** 与上一轮交接一致，未回退。其中 A08 仍显示 `approval content`——该探针 patch `Path.replace`，而实现已改为锁内原地写 + 预写日志，注入点不适用；对应用例为 `test_F01_editor_save_in_final_window_is_refused_not_lost`（真实子进程被拒）与 `test_R1_*`。

## 4. 残余风险与未验证项

1. **掉电耐久仍未验证**：`flush()` 无 `fsync`。本轮保证的是**进程中断**可恢复（日志具备持久化内容），不证明断电后日志本身完好。
2. **日志未做独立介质副本**：日志与笔记同卷，卷损坏时两者同失。
3. **F01 残余窗口**：`pre` 读取到锁获取之间仍有窗口；跨进程锁只阻止写入，不能替代崩溃事务（本轮以日志弥补）。
4. **F11 队列状态：部分完成**。「待审核」「未处理」视图仍都筛 `pending`，无法区分「未生成建议 / 已生成建议 / deferred」。本轮只实现 `pending_registrations` 注册队列，未完成审核队列语义。
5. **F06 YAML 子集**：`parse_meta` 为手写子集，折叠块 `>`、尾部换行、嵌套未知属性的语义未完整保持，不应称「标准 YAML 全兼容」。
6. **F04 路径替换窗口**：静态检查到实际打开之间仍存在窗口，未提供句柄级证据。
7. **F07 渲染安全**：正则中和不等于完整渲染器安全证明，GUI 网络行为未验证。
8. **F08 路径检测**：仍为黑名单正则，`~/x`、`%USERPROFILE%` 未覆盖；词表随请求发送不等于已审核。
9. **GUI / 真实模型 / 手机 / 独立介质**：均未执行。
10. **质量指标**：Phase 1 留出集 2.5%（本地规则），远低于执行书门槛；非本轮范围，但仍是 Phase 1 验收阻断项。

## 5. 修改文件清单

- `services/vault_core.py`：Journal、apply_transaction、recover_journals、link_for、resolve_link、relink、pending_registrations、vocab_digests、check_vocab、`_index_by_id` 容错、链接校验放宽为路径形式
- `services/remote_gate.py`：类型先于枚举
- `tools/lab.py`：`relink` 子命令、`validate` 报告待注册队列与未完成日志、明确 `meaning`
- `sandbox/verify_lab_delivery.py`：链接改为 `resolve_link` 解析
- `sandbox/demo_e2e.py`、`sandbox/r1_evidence.py`：证据脚本
- `tests/test_audit_round2.py`：13 项 R1–R6 回归
- `Knowledge-OS-Lab/`：重新演示后的实验库（含改名+relink 记录）
- `docs/LAB_GUIDE.md`、`PHASE_1_REVIEW.md`、`docs/audit/ASTRA_REVIEW_HANDOFF.md`：文档更新
