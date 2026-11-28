# Phase 1 审计回归结果

执行日期：2026-11-28。环境：Windows，Python 3.12.14，`PYTHONUTF8=1`。基线 `7ca27a5`。

## 1. 实际运行命令与结果

| 命令 | 结果 | 证据 |
|---|---|---|
| `python -m unittest discover -s tests -v` | **90 tests, OK**，0 失败，0 跳过 | `reports/astra/unittest.txt` |
| `python tools/lab.py validate` | passed；索引 10、12 域、8 主题、0 社区插件、Inbox 13 文件/0 未注册、回执 2 applied | `reports/astra/validate.txt` |
| `python sandbox/verify_lab_delivery.py` | 84 文件；ZIP 恢复 SHA-256 相等；**语义检查在原库与恢复副本均通过** | `reports/astra/delivery.txt` |
| `python sandbox/verify_research.py` | partial（Phase 0 字面基线 24/26，非 Phase 1 质量证据） | `reports/astra/research.txt` |
| `python docs/audit/astra_boundary_tests.py` | exit 0（仅表示执行完成） | `reports/astra/probe_after.txt` |
| `git diff --check` | exit 0（排除用户原稿 G02） | `reports/astra/diffcheck.txt` |

测试总数 90 = 审计前 62 + 本轮新增 28 项审计回归。原有测试数量仅作基线，不代表需求验收。

## 2. 并发与崩溃注入位置

| 注入点 | 方式 | 结果 | 测试 |
|---|---|---|---|
| 源文件：锁前编辑 | hook `_windows_exclusive_lock` 在加锁前写源文件 | 检测到冲突，保留三版，审批未应用，编辑器版本完整 | `test_F01_editor_write_before_lock_is_refused_and_kept` |
| 源文件：锁内编辑（跨进程） | 真实 `subprocess` 在锁内 `write_bytes` | 子进程被拒 `PermissionError`，源字节完整 | `test_F01_editor_save_in_final_window_is_refused_not_lost` |
| 源文件：干净写入 | 无注入 | 无 `.conflict` 残留 | `test_F01_clean_write_has_no_conflict_artifacts` |
| 候选：审批中修改/删除 | hook `apply_receipt` 前改候选 / 删候选 | 审批拒绝，笔记保持 pending，候选编辑保留 | `test_F01_candidate_edited_or_deleted_during_approval_is_reported` |
| 撤销：回执落盘后崩溃 | `atomic_write` 第 1 次放行、之后抛 `OSError` | 回执 pending、笔记仍 approved；`recover` 重放成功、幂等 | `test_F03_revoke_crash_after_receipt_is_reconciled_by_recover` |
| 撤销：审批后人工编辑 | 审批后改 aliases 再 revoke | 拒绝，原回执字节不变 | `test_F03_revoke_is_append_only_and_refuses_after_manual_edit` |
| 恢复：截断 JSON + 缺失源 | 损坏回执排在健康孤儿前；删另一笔记 | 2 项隔离，健康项继续，`already_applied=1` | `test_F09_corrupt_and_missing_events_are_isolated` |
| 恢复：损坏不阻断健康 | 损坏 + pending 回执 | 孤儿对账 1、隔离 1 | `test_F09_corrupt_receipt_does_not_block_healthy_orphan` |

**均为进程内注入或真实子进程，非实际掉电。** 掉电耐久未验证。

## 3. A01–A14 修复后观察与对应断言

| 探针 | 修复前 | 修复后观察 | 对应正式断言 |
|---|---|---|---|
| A01 原生笔记 | `2` | `0`（validate 通过） | `test_F05_register_plain_markdown_is_idempotent_and_keeps_bytes` |
| A02 裸标量 | VaultError | `null` | `test_F06_bare_scalars_quoted_lists_bom_crlf` |
| A03 BOM | VaultError | `null` | 同上 |
| A04 改名 | Note not found | `null` | `test_F06_rename_and_move_keep_identity` |
| A05 缺标记 | 接受 | 拒绝 | `test_F04_missing_or_forged_marker_is_refused` |
| A06 候选软链接 | 纳入 | 拒绝 | `test_F04_single_file_symlink_in_candidates_is_refused` |
| A07 根软链接 | 绕过 | 拒绝 | `test_F04_root_symlink_is_refused_before_resolve`、`..._junction_is_refused` |
| A08 编辑竞态 | 编辑丢失 | `approval content`（见 §4 反证） | `test_F01_editor_save_in_final_window_is_refused_not_lost` |
| A09 损坏回执 | 整批崩 | 隔离，健康项继续 | `test_F09_corrupt_and_missing_events_are_isolated` |
| A10 撤销崩溃 | 虚报 applied | 回执未落盘，状态一致（见 §4） | `test_F03_revoke_crash_after_receipt_is_reconciled_by_recover` |
| A11 同 ID 不同内容 | `true` | **`false`** | `test_F02_same_model_different_output_yields_different_id` |
| A12 待审核队列 | pending | pending（F11 改视图不改元数据） | Bases 定义；无代码断言 |
| A13 模型 Markdown | `true` | **`false`** | `test_F07_model_fields_render_as_plain_text` |
| A14 请求门禁 | 路径出站 | 拒绝 | `test_F08_note_with_personal_source_kind_is_refused`、`..._refusal_paths_make_zero_requests` |

## 4. 探针与实现不符项的反证

**A08**：探针 patch `Path.replace` 注入编辑。修复后 `atomic_write` 在持有跨进程锁时**不再 rename**（Windows 不允许替换被锁文件），改为锁内原地写，故探针注入点未触发，输出不反映缺陷。反证测试用真实子进程在锁内写入，Windows 返回 `PermissionError`，源文件字节完整。审计探针原样保留，未修改。

**A10**：探针让所有 `atomic_write` 抛错，撤销回执未落盘。事件未持久化等于未发生，`recover` 无可重放——这是正确的崩溃语义。反证测试在回执落盘后注入崩溃，验证重放。

## 5. 证据边界

| 类别 | 已验证 | 未验证 |
|---|---|---|
| Mock 协议 | F08 门禁、F10 契约与非法输出降级（`RecordingClient`，零真实请求） | — |
| 文件系统实测 | 跨进程锁、Junction、symlink、ZIP 恢复、语义一致性 | 掉电耐久、真实编辑器多进程压测 |
| GUI | — | Bases 视图、双链解析、Properties 序列化 |
| 真实 API | — | 远程分类质量（需密钥） |
| 真机 | — | 鸿蒙、同步、独立介质 |

**不得用空链接通过率替代 Recall@5。** Phase 1 留出集领域准确率 2.5%（本地规则），远程未测，质量门槛未达执行书要求。
